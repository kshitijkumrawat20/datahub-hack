"""
Fix Generator Module (Tier 1 Stretch Feature)
Generates preventive dbt source freshness tests and YAML configurations from incident postmortems using Gemini or Anthropic.
"""

import os
from typing import Optional
from dotenv import load_dotenv
from rich.console import Console

load_dotenv()
console = Console()

FIX_GEN_SYSTEM_PROMPT = """
You are an expert Data Reliability Engineer specializing in dbt (data build tool).
Your task is to analyze an incident postmortem and schema information from DataHub, and output a production-ready dbt `sources.yml` file.

REQUIREMENTS:
1. Extract exact dataset/table names, column names, and timestamp fields from the incident report.
2. Define a clean dbt source configuration block.
3. Include strict `freshness` checks (`warn_after` and `error_after` periods e.g. 12 hours / 24 hours).
4. Include `loaded_at_field` setting for the primary timestamp column.
5. Add dbt column-level tests (`not_null`, `unique`, `accepted_values`) for critical columns.
6. Output ONLY valid YAML content wrapped in ```yaml ... ``` code block.
"""


class FixGenerator:
    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.gemini_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
        self.anthropic_key = anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")

        if self.gemini_key:
            self.provider = "gemini"
            self.model = model or "gemini-2.5-flash"
        elif self.anthropic_key:
            self.provider = "anthropic"
            self.model = model or "claude-3-5-sonnet-20241022"
        else:
            self.provider = None
            self.model = model

    def generate_dbt_freshness_fix(self, incident_summary: str, output_path: Optional[str] = None) -> str:
        """Generate dbt sources.yml freshness test from an incident diagnosis."""
        if not self.provider:
            raise RuntimeError("GEMINI_API_KEY or ANTHROPIC_API_KEY is required to generate fixes.")

        console.print(f"[bold cyan]Generating preventive dbt freshness fix ({self.provider.upper()})...[/bold cyan]")

        if self.provider == "gemini":
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.gemini_key)
            prompt = f"{FIX_GEN_SYSTEM_PROMPT}\n\nHere is the incident diagnosis:\n\n{incident_summary}\n\nGenerate the preventive dbt sources.yml file."
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
            )
            yaml_output = response.text.strip()
        else:
            import anthropic

            client = anthropic.Anthropic(api_key=self.anthropic_key)
            response = client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=FIX_GEN_SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": f"Here is the incident diagnosis:\n\n{incident_summary}\n\nGenerate the preventive dbt sources.yml file."}
                ],
            )
            yaml_output = response.content[0].text.strip()

        # Clean codeblock wrappers if present
        if yaml_output.startswith("```yaml"):
            yaml_output = yaml_output.split("```yaml")[1].split("```")[0].strip()
        elif yaml_output.startswith("```"):
            yaml_output = yaml_output.split("```")[1].split("```")[0].strip()

        if output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(yaml_output)
            console.print(f"[bold green]Saved generated fix to:[/bold green] {output_path}")

        return yaml_output
