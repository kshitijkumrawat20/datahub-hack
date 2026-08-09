"""
MCP Bridge for DataHub
Connects to mcp-server-datahub over stdio via uvx, fetches tools, and handles tool invocation.
"""

import os
import sys
import asyncio
from typing import Dict, Any, List, Optional
from contextlib import AsyncExitStack
from dotenv import load_dotenv
from rich.console import Console

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()
console = Console()


def _sanitize_schema_for_gemini(obj: Any) -> Any:
    """Recursively strip fields unsupported by Gemini API and validate required property fields."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if k in ("additionalProperties", "additional_properties", "$schema", "title"):
                continue
            cleaned[k] = _sanitize_schema_for_gemini(v)
        if "type" in cleaned and isinstance(cleaned["type"], str):
            cleaned["type"] = cleaned["type"].upper()
        if "required" in cleaned and isinstance(cleaned["required"], list):
            props = cleaned.get("properties", {})
            if isinstance(props, dict):
                cleaned["required"] = [r for r in cleaned["required"] if r in props]
            if not cleaned["required"]:
                cleaned.pop("required", None)
        return cleaned
    elif isinstance(obj, list):
        return [_sanitize_schema_for_gemini(item) for item in obj]
    return obj


class DataHubMCPBridge:
    def __init__(
        self,
        gms_url: Optional[str] = None,
        gms_token: Optional[str] = None,
        enable_mutations: bool = True,
    ):
        self.gms_url = gms_url or os.getenv("DATAHUB_GMS_URL", "http://localhost:8080")
        self.gms_token = gms_token or os.getenv("DATAHUB_GMS_TOKEN", "")
        self.enable_mutations = enable_mutations

        self.exit_stack: Optional[AsyncExitStack] = None
        self.session: Optional[ClientSession] = None
        self.tools: List[Any] = []

    async def start(self):
        """Start the stdio connection to mcp-server-datahub subprocess using AsyncExitStack."""
        env = dict(os.environ)
        env["PYTHONWARNINGS"] = "ignore"
        env["DATAHUB_SKIP_CONFIG_CHECK"] = "true"
        env["DATAHUB_TELEMETRY_ENABLED"] = "false"
        env["DATAHUB_GMS_URL"] = self.gms_url
        env["DATAHUB_CLIENT_TIMEOUT"] = "120"
        env["DATAHUB_GRAPH_TIMEOUT"] = "120"
        env["DATAHUB_REST_EMITTER_TIMEOUT"] = "120"
        if self.gms_token:
            env["DATAHUB_GMS_TOKEN"] = self.gms_token

        if self.enable_mutations:
            env["TOOLS_IS_MUTATION_ENABLED"] = "true"
            env["SAVE_DOCUMENT_TOOL_ENABLED"] = "true"

        server_params = StdioServerParameters(
            command="uvx",
            args=["--quiet", "mcp-server-datahub"],
            env=env,
        )

        self.exit_stack = AsyncExitStack()
        try:
            read_stream, write_stream = await self.exit_stack.enter_async_context(stdio_client(server_params))
            self.session = await self.exit_stack.enter_async_context(ClientSession(read_stream, write_stream))

            await self.session.initialize()
            tools_result = await self.session.list_tools()
            self.tools = tools_result.tools
            return self.tools
        except Exception as e:
            await self.stop()
            raise RuntimeError(
                f"Failed to initialize DataHub MCP session: {e}\n"
                f"Please ensure DataHub GMS is running at {self.gms_url} (e.g. via `datahub docker quickstart`)."
            ) from e

    async def stop(self):
        """Clean up the MCP session and subprocess."""
        if self.exit_stack:
            try:
                await self.exit_stack.aclose()
            except Exception:
                pass
            self.exit_stack = None
            self.session = None

    def get_anthropic_tools(self) -> List[Dict[str, Any]]:
        """Convert MCP tools into Anthropic tool format."""
        anthropic_tools = []
        for tool in self.tools:
            input_schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", {})
            if hasattr(input_schema, "model_dump"):
                input_schema = input_schema.model_dump()
            elif hasattr(input_schema, "dict"):
                input_schema = input_schema.dict()

            if isinstance(input_schema, dict) and "type" not in input_schema:
                input_schema["type"] = "object"

            anthropic_tools.append({
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": input_schema,
            })
        return anthropic_tools

    def get_gemini_tools(self) -> List[Any]:
        """Convert MCP tools into Gemini Tool format for google-genai SDK."""
        from google.genai import types

        function_declarations = []
        for tool in self.tools:
            input_schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", {})
            if hasattr(input_schema, "model_dump"):
                input_schema = input_schema.model_dump()
            elif hasattr(input_schema, "dict"):
                input_schema = input_schema.dict()

            schema_dict = dict(input_schema) if isinstance(input_schema, dict) else {}
            clean_params = _sanitize_schema_for_gemini(schema_dict)
            if "type" not in clean_params:
                clean_params["type"] = "OBJECT"

            fd = types.FunctionDeclaration(
                name=tool.name,
                description=tool.description or "",
                parameters=clean_params,
            )
            function_declarations.append(fd)

        return [types.Tool(function_declarations=function_declarations)]

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Call an MCP tool and return result text."""
        if not self.session:
            raise RuntimeError("MCP Bridge session is not started.")

        try:
            result = await self.session.call_tool(tool_name, arguments=arguments)
            output_parts = []
            for content in result.content:
                if hasattr(content, "text"):
                    output_parts.append(content.text)
                else:
                    output_parts.append(str(content))
            return "\n".join(output_parts) if output_parts else "Success (no text output)"
        except Exception as e:
            return f"Error executing tool {tool_name}: {str(e)}"


async def main():
    console.print("[bold cyan]Testing DataHub MCP Bridge...[/bold cyan]")
    bridge = DataHubMCPBridge()
    try:
        tools = await bridge.start()
        console.print(f"[bold green]Connected! Discovered {len(tools)} tools:[/bold green]\n")
        for tool in tools:
            console.print(f" • [bold yellow]{tool.name}[/bold yellow]: {tool.description[:80]}...")
    except Exception as e:
        console.print(f"[bold red]Failed to connect to DataHub MCP Server:[/bold red] {e}")
    finally:
        await bridge.stop()

if __name__ == "__main__":
    asyncio.run(main())
