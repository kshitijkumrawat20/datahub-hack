"""
CLI Interface for DataHub Incident Copilot
Usage:
  uv run python -m datahub_agent.cli diagnose "Investigate stale table in nyc-taxi pipeline"
  uv run python -m datahub_agent.cli test-mcp
  uv run python -m datahub_agent.cli watch --query "taxi"
"""

import sys
import os
import argparse
import asyncio
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown

from datahub_agent.agent import DataHubIncidentAgent
from datahub_agent.mcp_bridge import DataHubMCPBridge
from datahub_agent.fix_generator import FixGenerator

load_dotenv()
console = Console()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datahub-copilot",
        description="DataHub Incident Copilot — Lineage-aware incident diagnosis & write-back agent",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # diagnose command
    diag_parser = subparsers.add_parser("diagnose", help="Investigate a data pipeline incident")
    diag_parser.add_argument("query", type=str, help="Incident description or target table name")
    diag_parser.add_argument("--no-fix", action="store_true", help="Skip preventive fix generation")
    diag_parser.add_argument("--output-dir", type=str, default="examples", help="Directory to save report and fix artifacts")

    # test-mcp command
    subparsers.add_parser("test-mcp", help="Test connection to DataHub MCP server")

    # watch command
    watch_parser = subparsers.add_parser("watch", help="Sweep assets for freshness or pipeline issues")
    watch_parser.add_argument("--query", type=str, default="taxi", help="Domain or keyword to sweep")

    return parser


async def run_diagnose(query: str, generate_fix: bool = True, output_dir: str = "examples"):
    console.print(Panel(f"[bold green]DataHub Incident Copilot[/bold green]\nInvestigating: [yellow]{query}[/yellow]"))
    
    agent = DataHubIncidentAgent()
    try:
        report_text = await agent.diagnose_incident(query)
        
        console.print("\n" + "="*80)
        console.print(Markdown(report_text))
        console.print("="*80 + "\n")

        # Save sample incident report artifact
        report_path = os.path.join(output_dir, "incident_reports", "incident_report.md")
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(f"# DataHub Incident Postmortem Report\n\nQuery: {query}\n\n" + report_text)
        console.print(f"[bold green]Saved incident report to:[/bold green] {report_path}")

        # Generate preventive dbt fix if requested
        if generate_fix and os.getenv("ANTHROPIC_API_KEY"):
            try:
                fix_gen = FixGenerator()
                fix_path = os.path.join(output_dir, "generated_fixes", "dbt_freshness_sources.yml")
                fix_gen.generate_dbt_freshness_fix(report_text, output_path=fix_path)
            except Exception as e:
                console.print(f"[yellow]Could not generate dbt fix:[/yellow] {e}")

    except Exception as e:
        console.print(f"[bold red]Incident diagnosis failed:[/bold red] {e}")
        sys.exit(1)


async def run_test_mcp():
    console.print("[bold cyan]Running DataHub MCP Bridge test...[/bold cyan]")
    bridge = DataHubMCPBridge()
    try:
        tools = await bridge.start()
        console.print(f"[bold green]Successfully connected! {len(tools)} tools available:[/bold green]")
        for t in tools:
            console.print(f"  • [bold yellow]{t.name}[/bold yellow]: {t.description[:90]}...")
    except Exception as e:
        console.print(f"[bold red]MCP Test Failed:[/bold red] {e}")
    finally:
        await bridge.stop()


async def run_watch(query: str):
    watch_prompt = f"Sweep all assets matching query '{query}' in DataHub. Identify any datasets with freshness issues, missing lineage, or planted errors, and file incidents for any broken pipelines found."
    await run_diagnose(watch_prompt, generate_fix=True)


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "diagnose":
        asyncio.run(run_diagnose(args.query, generate_fix=not args.no_fix, output_dir=args.output_dir))
    elif args.command == "test-mcp":
        asyncio.run(run_test_mcp())
    elif args.command == "watch":
        asyncio.run(run_watch(args.query))


if __name__ == "__main__":
    main()
