# DataHub AI Incident Copilot

> An autonomous, lineage-aware AI agent that walks DataHub's metadata graph to diagnose broken data pipelines, writes postmortem reports & tags back to DataHub, and generates preventive dbt freshness checks so the next person (or next agent) inherits the fix.

Built for **Build with DataHub: The Agent Hackathon**  
**Categories:** Agents That Do Real Work (primary) + Metadata-Aware Code Generation (secondary)  
**License:** Apache-2.0

---

## 🌟 Narrative & Overview

Data pipelines break silently: a table goes stale, a column shifts upstream, or an ingestion job stalls. Investigating these failures requires manually reconstructing lineage, finding blast radius, and notifying stakeholders. Too often, nobody writes down what broke or why, forcing the next engineer to start from zero when the failure recurs.

**DataHub AI Incident Copilot** solves this by closing the loop:
1. **Traversing DataHub's Graph**: Uses `mcp-server-datahub` over stdio to search entities, inspect schemas, and walk upstream/downstream lineage.
2. **Diagnosing Root Cause & Blast Radius**: Pinpoints the exact breaking node (e.g. dbt materialized view SLA failure) and maps affected downstream dashboards and charts.
3. **Closing the Loop (Write-Back)**: Tags broken datasets (`add_tags`), updates descriptions (`update_description`), and saves formal incident postmortems as DataHub documents (`save_document`).
4. **Preventive Guardrails**: Automatically generates concrete dbt `sources.yml` source freshness tests to prevent future occurrences.

---

## 🛠️ Tech Stack & Architecture

- **AI Model Provider**: **Google Gemini API** (`google-genai` SDK with `gemini-2.5-flash`) or Anthropic Claude API (`anthropic` SDK)
- **Package & Environment Manager**: [Astral `uv`](https://astral.sh/uv) (exclusively used for dependency management and execution)
- **Metadata Integration**: DataHub MCP Server (`mcp-server-datahub`) over `stdio`
- **DataHub Backend**: Self-hosted local DataHub instance (`datahub docker quickstart`)
- **Interactive Terminal UI**: `prompt_toolkit` + `rich` for a **Claude Code / Gemini CLI** style interactive shell interface

---

## 🚀 Quickstart & Setup Guide

### 1. Prerequisites Setup

Ensure `uv` and Docker Desktop are installed:

```bash
# Check uv version
uv --version

# Ensure Docker is running for DataHub quickstart
docker ps
```

### 2. Launch Local DataHub Instance & Load Sample DataPack

Start DataHub local quickstart (GMS on `http://localhost:8080`, UI on `http://localhost:9002`):

```bash
# Start DataHub local backend
uv run datahub docker quickstart

# Load the showcase-ecommerce sample pipeline (use --force to bypass version checks)
uv run datahub datapack load showcase-ecommerce --force
```

### 3. Environment Configuration

Copy `.env.example` to `.env` and set your API key:

```bash
cp .env.example .env
```

Edit `.env`:
```ini
GEMINI_API_KEY=your_gemini_api_key_here
DATAHUB_GMS_URL=http://localhost:8080
TOOLS_IS_MUTATION_ENABLED=true
SAVE_DOCUMENT_TOOL_ENABLED=true
DATAHUB_CLIENT_TIMEOUT=120
```

### 4. Install Dependencies

Sync project dependencies using `uv`:

```bash
uv sync
```

---

## 💻 Usage & CLI Modes

### Mode 1: Interactive Claude Code-Style Terminal CLI (Recommended)

Launch the interactive prompt session:

```bash
uv run datahub-copilot
```

Prompt interface features:
```text
 ╭─[DataHub Copilot]
 ╰─> Investigate stale dataset or pipeline issue in showcase-ecommerce
```
- **Slash Commands**:
  - `/help` — Display prompt suggestions and command list
  - `/status` — Test live DataHub GMS (`http://localhost:8080`) connection and active MCP tools
  - `/clear` — Clear terminal screen
  - `/exit` — Exit interactive session
- **History & Autocomplete**: Press `Up / Down` arrows to navigate previous prompt history.

---

### Mode 2: Direct Terminal Command Execution

Run a single incident diagnosis directly from your terminal:

```bash
uv run datahub-copilot diagnose "Investigate stale dataset or pipeline issue in showcase-ecommerce"
```

The agent will autonomously:
1. Walk upstream lineage to find broken tables
2. Tag the broken dataset in DataHub GMS
3. Update dataset description with incident details
4. Save a DataHub Postmortem Document under Shared Documents
5. Generate a dbt `sources.yml` freshness test in `examples/generated_fixes/`

---

### Mode 3: Test MCP Server Connectivity

Verify connection to the local DataHub instance over MCP stdio:

```bash
uv run datahub-copilot test-mcp
```

---

## 📍 Verifying Evidence in DataHub Web UI

After running an investigation, verify the results in the DataHub UI (`http://localhost:9002`):

1. **Root Cause dbt Model**: Navigate to `ORDER_ENTRY_DB.analytics.order_details` — view the **updated description** containing incident details.
2. **Lineage Tab**: Click the **Lineage** tab on `order_details` to inspect upstream raw tables and downstream Looker Explore & Dashboard (`dashboards.53`).
3. **DataHub Incident Document**: Click **Documents** in the left sidebar under *Context* to inspect the saved **DataHub Incident Postmortem Report** (`urn:li:document:shared-9ed20048-4f97-412f-a72b-118ad661c3f4`).

---

## 📁 Repository Structure

```
datahub-incident-copilot/
├── LICENSE                   # Apache-2.0 License
├── README.md                 # Documentation & Setup Guide
├── pyproject.toml            # Project definition & dependencies managed by uv
├── uv.lock                   # Lockfile generated by uv
├── .env.example              # Environment template
├── src/
│   └── datahub_agent/
│       ├── __init__.py
│       ├── mcp_bridge.py     # DataHub MCP stdio bridge & tool conversion
│       ├── agent.py          # Dual Gemini / Claude tool-use incident agent
│       ├── fix_generator.py  # dbt source freshness generator
│       └── cli.py            # Claude Code style interactive TUI & CLI commands
└── examples/
    ├── incident_reports/     # Sample agent postmortem reports
    └── generated_fixes/      # Generated dbt freshness YAML fixes
```

---

## ⚖️ License

Distributed under the **Apache-2.0 License**. See [`LICENSE`](file:///c:/Users/hp/Desktop/Hackathons/datahub-hack/LICENSE) for details.
