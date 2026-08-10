"""
DataHub Incident Copilot — Claude Code / Gemini CLI-style Interactive TUI REPL
Usage:
  uv run datahub-copilot                     # Launches Claude-Code-style interactive TUI prompt
  uv run datahub-copilot diagnose "query"    # Single query diagnosis
  uv run datahub-copilot test-mcp            # Verify MCP server bridge
"""

import sys
import os
import argparse
import asyncio
from typing import Optional
from dotenv import load_dotenv

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.live import Live
from rich.spinner import Spinner
from rich.layout import Layout
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from rich.style import Style

from prompt_toolkit import PromptSession
from prompt_toolkit.styles import Style as PTStyle
from prompt_toolkit.history import FileHistory
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory

from datahub_agent.agent import DataHubIncidentAgent
from datahub_agent.mcp_bridge import DataHubMCPBridge
from datahub_agent.fix_generator import FixGenerator

load_dotenv()
console = Console()

# Custom prompt_toolkit styling for Claude Code CLI aesthetic
prompt_style = PTStyle.from_dict({
    'prompt': '#06b6d4 bold',
    'arrow': '#38bdf8 bold',
    'input': '#f8fafc',
})

def print_header():
    console.clear()
    banner = Text()
    banner.append(" DataHub AI Incident Copilot ", style="bold white on #0284c7")
    banner.append("  v1.0.0 (Autonomous Observability & Remediation)\n", style="bold cyan")
    
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Key", style="dim cyan")
    table.add_column("Val", style="bold white")
    
    table.add_row("GMS Endpoint", "http://localhost:8080 (Online)")
    table.add_row("AI Engine", "Google Gemini 2.5 Flash (via DataHub MCP)")
    table.add_row("Active Tools", "18 MCP Tools (search, lineage, save_document, etc.)")
    table.add_row("Commands", "Type your query, or /help, /status, /clear, /exit")

    console.print(Panel(
        table,
        title=banner,
        title_align="left",
        border_style="cyan",
        subtitle="[dim]Press Ctrl+C or type /exit to leave[/dim]",
        subtitle_align="right"
    ))

def print_help():
    help_md = """
### 💡 Available Slash Commands:
- `/diagnose <query>` - Run lineage-aware incident diagnosis on a dataset or pipeline.
- `/status` - Check DataHub GMS server health and MCP tool bridge.
- `/clear` - Clear the terminal screen.
- `/exit` or `/quit` - Exit the interactive copilot session.

### 📝 Example Prompts:
- `Investigate stale dataset or pipeline issue in showcase-ecommerce`
- `Check schema drift in customer_orders pipeline`
- `Show downstream blast radius for ORDER_ENTRY_DB.analytics.order_details`
"""
    console.print(Panel(Markdown(help_md), title="[bold cyan]Copilot Help & Usage[/bold cyan]", border_style="blue"))

async def run_diagnose_interactive(agent: DataHubIncidentAgent, query: str):
    console.print(f"\n[bold cyan]╭─[Copilot Investigating][/bold cyan]")
    console.print(f"[bold cyan]╰─>[/bold cyan] [yellow]{query}[/yellow]\n")

    with Live(Spinner("dots", text="[cyan]Initializing DataHub MCP Bridge & Gemini Agent...[/cyan]"), refresh_per_second=10) as live:
        try:
            live.update(Spinner("dots", text="[cyan]Traversing catalog lineage graph via MCP tools...[/cyan]"))
            report_text = await agent.diagnose_incident(query)
            live.stop()

            console.print(Panel(
                Markdown(report_text),
                title="[bold green]Diagnosis & Remediation Report[/bold green]",
                border_style="green"
            ))

            # Auto-save report artifact
            output_dir = "examples"
            report_path = os.path.join(output_dir, "incident_reports", "incident_report.md")
            os.makedirs(os.path.dirname(report_path), exist_ok=True)
            with open(report_path, "w", encoding="utf-8") as f:
                f.write(f"# DataHub Incident Postmortem Report\n\nQuery: {query}\n\n" + report_text)
            console.print(f" [dim text]Artifact saved to: {report_path}[/dim text]\n")

        except Exception as e:
            live.stop()
            console.print(f"[bold red]❌ Diagnosis Error:[/bold red] {e}\n")

async def run_cli_tui():
    print_header()
    history_file = os.path.expanduser("~/.datahub_copilot_history")
    session = PromptSession(
        history=FileHistory(history_file),
        auto_suggest=AutoSuggestFromHistory(),
        style=prompt_style
    )

    agent = DataHubIncidentAgent()

    while True:
        try:
            user_input = await session.prompt_async([
                ('class:prompt', '╭─['),
                ('class:arrow', 'DataHub Copilot'),
                ('class:prompt', ']\n╰─> '),
            ])
            user_input = user_input.strip()

            if not user_input:
                continue

            if user_input in ["/exit", "/quit", "exit", "quit"]:
                console.print("[cyan]Goodbye! DataHub Incident Copilot session closed.[/cyan]")
                break
            elif user_input == "/clear":
                print_header()
                continue
            elif user_input == "/help":
                print_help()
                continue
            elif user_input == "/status":
                await run_test_mcp()
                continue
            elif user_input.startswith("/diagnose "):
                query = user_input[10:].strip()
                await run_diagnose_interactive(agent, query)
            else:
                await run_diagnose_interactive(agent, user_input)

        except (KeyboardInterrupt, EOFError):
            console.print("\n[cyan]Session interrupted. Exiting...[/cyan]")
            break

async def run_test_mcp():
    console.print("[bold cyan]Testing DataHub GMS & MCP Bridge...[/bold cyan]")
    bridge = DataHubMCPBridge()
    try:
        tools = await bridge.start()
        console.print(f"[bold green]Connected! {len(tools)} MCP tools registered:[/bold green]")
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Tool Name", style="yellow")
        table.add_column("Description", style="white")
        for t in tools[:8]:
            table.add_row(t.name, t.description[:75] + "...")
        console.print(table)
    except Exception as e:
        console.print(f"[bold red]MCP Test Failed:[/bold red] {e}")
    finally:
        await bridge.stop()

def main():
    parser = argparse.ArgumentParser(
        prog="datahub-copilot",
        description="DataHub Incident Copilot — Claude Code style interactive TUI & CLI agent",
    )
    subparsers = parser.add_subparsers(dest="command", required=False)

    diag_parser = subparsers.add_parser("diagnose", help="Investigate a data pipeline incident")
    diag_parser.add_argument("query", type=str, help="Incident description")

    subparsers.add_parser("test-mcp", help="Test connection to DataHub MCP server")

    args = parser.parse_args()

    if args.command == "diagnose":
        agent = DataHubIncidentAgent()
        asyncio.run(run_diagnose_interactive(agent, args.query))
    elif args.command == "test-mcp":
        asyncio.run(run_test_mcp())
    else:
        # Default: Launch Claude Code style interactive TUI
        asyncio.run(run_cli_tui())

if __name__ == "__main__":
    main()
