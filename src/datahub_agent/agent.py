"""
DataHub Incident Agent
Orchestrates AI tool-use loop with mcp-server-datahub using Google Gemini or Anthropic Claude.
"""

import os
import sys
import asyncio
from typing import Dict, Any, List, Optional, Callable
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel

from datahub_agent.mcp_bridge import DataHubMCPBridge

load_dotenv()
console = Console()

SYSTEM_PROMPT = """
You are DataHub Incident Copilot, an expert Data Reliability & Incident Resolution AI Agent.
Your job is to investigate broken data pipelines by exploring DataHub's lineage graph, diagnose root causes, assess blast radius, write postmortems & tags back to DataHub, and recommend preventive measures.

PLAYBOOK:
1. SEARCH & LOCATE:
   - Use `search` to find datasets, pipelines, or entities mentioned in the query.
   - Use `get_entities` to fetch detailed metadata and properties of the target asset.

2. INSPECT SCHEMA & OPERATIONAL CONTEXT:
   - Use `list_schema_fields` to inspect schema, data types, and primary/foreign keys.
   - Use `get_dataset_queries` to inspect query history or usage patterns if needed.

3. TRACE LINEAGE & BLAST RADIUS:
   - Use `get_lineage` to inspect upstream inputs and downstream outputs.
   - Use `get_lineage_paths_between` to find multi-hop lineage connections.
   - Identify the exact root cause node (e.g., an upstream table that stopped updating, a broken schema shift, or an invalid job).
   - List all impacted downstream tables, dashboards, and downstream dependencies (blast radius).

4. WRITE BACK TO DATAHUB GRAPH (CRITICAL):
   - You MUST write your findings back into DataHub to preserve context for the team!
   - Use `add_tags` to attach tags such as `incident`, `stale_upstream`, or `freshness_issue` to the root cause dataset.
   - Use `update_description` on the broken asset to document the incident details.
   - Use `save_document` to file a formal Incident Report document in DataHub.

5. COMPREHENSIVE INCIDENT SUMMARY:
   Provide a clear, markdown-formatted final report containing:
   - **Executive Summary**: What broke and why.
   - **Root Cause Asset**: Name, URN, and specific failure mechanism.
   - **Lineage Analysis**: Upstream chain and hop count.
   - **Blast Radius**: Impacted downstream datasets and dashboards.
   - **DataHub Graph Write-Back Status**: Confirmation of tags added, description updated, and document saved.
   - **Preventive Recommendations**: Actionable steps to prevent recurrence.
"""


class DataHubIncidentAgent:
    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        model: Optional[str] = None,
        gms_url: Optional[str] = None,
        gms_token: Optional[str] = None,
    ):
        self.gemini_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
        self.anthropic_key = anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
        self.gms_url = gms_url
        self.gms_token = gms_token
        self.bridge = DataHubMCPBridge(gms_url=gms_url, gms_token=gms_token)

        if self.gemini_key:
            self.provider = "gemini"
            self.model = model or "gemini-2.5-flash"
        elif self.anthropic_key:
            self.provider = "anthropic"
            self.model = model or "claude-3-5-sonnet-20241022"
        else:
            self.provider = None
            self.model = model

    async def diagnose_incident(
        self,
        query: str,
        max_turns: int = 15,
        on_tool_call: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> str:
        """Run incident diagnosis agent loop."""
        if not self.provider:
            raise RuntimeError(
                "Neither GEMINI_API_KEY nor ANTHROPIC_API_KEY is set in environment.\n"
                "Please set GEMINI_API_KEY in your .env or environment."
            )

        console.print(
            Panel(
                f"[bold green]Starting Incident Diagnosis ({self.provider.upper()} - {self.model})[/bold green]\nQuery: {query}",
                title="DataHub Incident Copilot",
            )
        )

        tools = await self.bridge.start()

        try:
            if self.provider == "gemini":
                return await self._run_gemini_loop(query, max_turns, on_tool_call)
            else:
                return await self._run_anthropic_loop(query, max_turns, on_tool_call)
        finally:
            await self.bridge.stop()
            console.print("\n[bold green]Investigation completed.[/bold green]")

    async def _run_gemini_loop(
        self,
        query: str,
        max_turns: int,
        on_tool_call: Optional[Callable[[str, Dict[str, Any]], None]],
    ) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.gemini_key)
        gemini_tools = self.bridge.get_gemini_tools()

        console.print(f"[dim]Connected to DataHub MCP server via Gemini ({len(self.bridge.tools)} tools registered).[/dim]\n")

        chat = client.chats.create(
            model=self.model,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=gemini_tools,
            ),
        )

        turns = 0
        final_text = ""
        current_prompt = query

        while turns < max_turns:
            turns += 1
            console.print(f"[dim]Turn {turns}/{max_turns}...[/dim]")

            response = await asyncio.to_thread(chat.send_message, current_prompt)

            if response.text:
                final_text += response.text + "\n"

            # Check if function calls were requested
            if not response.function_calls:
                break

            # Process function call responses
            function_responses = []
            for call in response.function_calls:
                tool_name = call.name
                tool_args = dict(call.args) if call.args else {}

                console.print(f" -> [bold yellow]Calling Tool:[/bold yellow] [bold cyan]{tool_name}[/bold cyan] args={tool_args}")
                if on_tool_call:
                    on_tool_call(tool_name, tool_args)

                tool_output = await self.bridge.call_tool(tool_name, tool_args)
                console.print(f"    [dim]Output ({len(tool_output)} chars): {tool_output[:120]}...[/dim]")

                function_responses.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response={"result": tool_output},
                    )
                )

            # Send function responses back in next turn
            current_prompt = function_responses

        return final_text

    async def _run_anthropic_loop(
        self,
        query: str,
        max_turns: int,
        on_tool_call: Optional[Callable[[str, Dict[str, Any]], None]],
    ) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self.anthropic_key)
        anthropic_tools = self.bridge.get_anthropic_tools()
        console.print(f"[dim]Connected to DataHub MCP server via Claude ({len(anthropic_tools)} tools registered).[/dim]\n")

        messages = [{"role": "user", "content": query}]
        turns = 0
        final_text = ""

        while turns < max_turns:
            turns += 1
            console.print(f"[dim]Turn {turns}/{max_turns}...[/dim]")

            response = client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=anthropic_tools,
                messages=messages,
            )

            assistant_message_content = []
            tool_use_blocks = []

            for block in response.content:
                if block.type == "text":
                    assistant_message_content.append(block)
                    final_text += block.text + "\n"
                elif block.type == "tool_use":
                    assistant_message_content.append(block)
                    tool_use_blocks.append(block)

            messages.append({"role": "assistant", "content": assistant_message_content})

            if response.stop_reason != "tool_use" or not tool_use_blocks:
                break

            tool_results_content = []
            for tool_call in tool_use_blocks:
                tool_name = tool_call.name
                tool_args = tool_call.input

                console.print(f" -> [bold yellow]Calling Tool:[/bold yellow] [bold cyan]{tool_name}[/bold cyan] args={tool_args}")
                if on_tool_call:
                    on_tool_call(tool_name, tool_args)

                tool_output = await self.bridge.call_tool(tool_name, tool_args)
                console.print(f"    [dim]Output ({len(tool_output)} chars): {tool_output[:120]}...[/dim]")

                tool_results_content.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": tool_output,
                })

            messages.append({"role": "user", "content": tool_results_content})

        return final_text
