# DataHub Incident Copilot — Project Plan

**Hackathon:** Build with DataHub: The Agent Hackathon
**Categories:** Agents That Do Real Work (primary) + Metadata-Aware Code Generation (secondary)
**One-liner:** An agent that finds broken data pipelines by walking DataHub's lineage
graph, diagnoses root cause, writes an incident report + tags back into DataHub, and
generates a preventive check — so the next person, or the next agent, inherits the fix.

This file is the spec. A coding agent (Claude Code or similar) should be able to read
this top to bottom and build the whole thing without further clarification. Where a
decision was made for you (tech choice, scope cut), the reasoning is included so you
can safely deviate if you hit a wall — just don't silently drop the write-back step,
it's the whole point of the submission.

---

## 1. Problem & narrative

Data pipelines break silently. A table goes stale, a dependency shifts a column, an
upstream job fails quietly — and nobody finds out until a dashboard looks wrong three
hops downstream. The person who eventually investigates has to manually reconstruct
lineage, figure out who's affected, and — critically — usually doesn't write any of
that down anywhere durable. The next time it happens (often the same failure mode),
someone starts from zero again.

DataHub already stores the graph that makes this diagnosable (lineage, schema, usage,
ownership). This project puts an agent on top of that graph that does the diagnosis
*and* closes the loop by writing what it learned back into the graph, plus generating
a concrete guardrail so the failure doesn't recur unnoticed.

**Demo scenario:** load the `nyc-taxi` sample datapack (ships with a 3-stage pipeline
and *planted* freshness issues — see §5). Ask the agent to investigate. It finds the
break, explains the root cause and blast radius, tags the broken asset, files an
incident report as a DataHub document, and proposes a dbt freshness test that would
have caught it.

---

## 2. Judging-criteria alignment (keep this visible while building)

| Criterion | How this project satisfies it |
|---|---|
| **Use of DataHub** | Reads lineage/schema/usage via the MCP server *and* writes back (tags, description, a saved document) — goes beyond read-only. |
| **Technical execution** | A real tool-use agent loop against a live DataHub instance, not a mock. Must actually run end-to-end for the demo. |
| **Originality** | DataHub's own `datahub-quality` skill finds unhealthy assets; this goes further by auto-filing the postmortem and generating a specific preventive artifact from the real schema. |
| **Real-world usefulness** | "Why did this table break and who's affected" is a constant, unglamorous problem every data team has. |
| **Submission quality** | Clean 3-act demo: break → diagnose → prevent. Easy to film, easy for a judge to follow without running the code. |
| **Bonus: OSS contribution** | If you hit a rough edge in `mcp-server-datahub` or `datahub-skills` while building, file it — see §10. |

---

## 3. Tech stack

| Layer | Choice | Why |
|---|---|---|
| DataHub instance | `datahub docker quickstart` (self-hosted, local) | Fastest path to a real GMS backend; no cloud account needed. |
| Sample data | `nyc-taxi` datapack | Ships with a pre-broken 3-stage pipeline (planted freshness issues) — no need to invent a broken pipeline. |
| Agent ↔ DataHub | `mcp-server-datahub` (PyPI, Apache-2.0) over **stdio**, launched via `uvx` | Official DataHub MCP server; stdio avoids needing to expose a network port. |
| LLM | Claude via the Anthropic API (`anthropic` Python SDK) | Native tool-use loop; MCP tool schemas map ~1:1 onto Anthropic's tool format. |
| Agent language | Python 3.11+ | `mcp` and `anthropic` SDKs are both first-class in Python; matches `mcp-server-datahub`'s own runtime requirement (Python ≥3.11). |
| CLI/UX | `argparse` + `rich` | Zero-friction demo: one terminal command, readable output. Skip a web UI unless Tier 2 time allows (see §7). |
| Fix generation (stretch) | Separate, simpler Claude call (no tools) that turns a diagnosis into a dbt `sources.yml` freshness block | Keeps the code-gen path auditable and independent of the investigation loop. |
| License | Apache-2.0 `LICENSE` file at repo root | Hard submission requirement — must be detectable in the GitHub "About" section. |

**Explicitly not used for the MVP:** the `datahub-skills` Claude Code plugin. It's a
great fit for *interactively* working the catalog inside Claude Code, but the
submission needs to be "a working software application" with your own orchestration
code — not a transcript of slash-commands. If you want to reference it, do so as
prior art in the README, not as the thing you're submitting.

---

## 4. Architecture

```
                 ┌───────────────────────────┐
                 │   DataHub context graph    │
                 │ (schemas, lineage, quality) │
                 └──────────────┬─────────────┘
                                │ MCP (stdio)
                                ▼
                 ┌───────────────────────────┐
                 │   Agent: watches & diagnoses │
                 │   search → get_lineage →     │
                 │   get_lineage_paths_between → │
                 │   get_dataset_queries          │
                 └──────────────┬─────────────┘
                                │
                 ┌──────────────┴──────────────┐
                 ▼                              ▼
   ┌───────────────────────┐      ┌───────────────────────┐
   │ Writes back to graph   │      │  Generates a fix        │
   │ add_tags,               │      │  dbt freshness test,    │
   │ update_description,     │      │  written to examples/    │
   │ save_document            │      │                           │
   └──────────────┬──────────┘      └──────────────┬────────────┘
                  │                                 │
                  └───────────────┬─────────────────┘
                                  ▼
                  Team & next agent inherit the context
```

Two processes at runtime:
1. `mcp-server-datahub`, spawned as a subprocess over stdio, talking to the local
   DataHub GMS at `http://localhost:8080`.
2. The Python agent (`src/datahub_agent/agent.py`), which holds the MCP session,
   converts DataHub's tool catalog into Anthropic tool specs, and runs the
   request/tool-call/tool-result loop with Claude until it produces a final answer.

---

## 5. DataHub dependencies (exhaustive list)

| Dependency | Purpose | Install |
|---|---|---|
| Docker Desktop (8GB+ RAM) | Backs `datahub docker quickstart` | manual install |
| `acryl-datahub` (DataHub CLI) | `datahub docker quickstart`, `datahub datapack load` | `pip install acryl-datahub` or `brew install datahub-project/tap/datahub` |
| DataHub GMS + frontend (via quickstart) | The actual metadata backend + UI (`localhost:9002` UI, `localhost:8080` GMS API) | `datahub docker quickstart` |
| `nyc-taxi` datapack | Pre-loaded 3-stage pipeline with planted freshness issues — the demo's "broken thing" | `datahub datapack load nyc-taxi` |
| `mcp-server-datahub` (PyPI, Apache-2.0, Python ≥3.11) | Exposes DataHub as MCP tools over stdio | launched via `uvx mcp-server-datahub` (no separate install needed if `uv` is present) |
| `uv` / `uvx` | Runs `mcp-server-datahub` without a manual venv | `curl -LsSf https://astral.sh/uv/install.sh \| sh` (see astral.sh/uv) |
| `DATAHUB_GMS_URL` | Env var the MCP server uses to find your DataHub instance | `http://localhost:8080` for local quickstart |
| `DATAHUB_GMS_TOKEN` | Personal access token | Not required for a stock local quickstart (auth disabled by default); generate one in Settings → Access Tokens if you've enabled auth |
| `TOOLS_IS_MUTATION_ENABLED=true` | Turns on `add_tags`, `update_description`, `save_document`, etc. | Set in the MCP server's env — **required**, this project is unusable without it |
| `SAVE_DOCUMENT_TOOL_ENABLED=true` | Enables filing the incident report as a document | Default is already `true`, set explicitly for clarity |

MCP tools this project actually calls (all from `mcp-server-datahub`):
`search`, `list_schema_fields`, `get_entities`, `get_lineage`,
`get_lineage_paths_between`, `get_dataset_queries` (read path), then
`add_tags`, `update_description`, `save_document` (write-back path).

---

## 6. Feature list

### Tier 0 — MVP (must ship; this is the whole story)
- [ ] DataHub running locally with `nyc-taxi` loaded.
- [ ] `mcp_bridge.py`: stdio connection to `mcp-server-datahub`, tool discovery,
      tool-call passthrough. `python -m datahub_agent.mcp_bridge` prints the live
      tool catalog as a connectivity smoke test.
- [ ] `agent.py`: Anthropic tool-use loop implementing the playbook in the system
      prompt — search → understand → trace lineage → assess blast radius →
      **write back** (tags + description + saved incident document).
- [ ] `cli.py`: `python -m datahub_agent.cli diagnose "<question>"` runs the loop
      end-to-end and prints the final diagnosis.
- [ ] Verify in the DataHub UI after a run: the broken dataset has a new tag/
      description, and a new document exists under Shared documents.
- [ ] One real incident report actually produced by the agent, saved as a sample
      in `examples/incident_reports/` for judges who don't run the code.

**Done when:** you can run one CLI command against a freshly loaded `nyc-taxi`
instance and watch the agent find the planted freshness issue, explain it correctly,
and leave visible evidence of that in the DataHub UI.

### Tier 1 — Stretch (adds the code-gen story, do this if Tier 0 finishes early)
- [ ] `fix_generator.py`: takes the agent's incident summary and asks Claude
      (separate, tool-free call) to emit a dbt `sources.yml` freshness block using
      the *real* table/column names from the investigation.
- [ ] Write 2–3 generated fixes into `examples/generated_fixes/` from real runs —
      this satisfies the submission's "include sample generated artifacts" guidance.
- [ ] `watch` CLI command: sweep a whole topic/domain (`--query taxi`) instead of one
      named asset, so the demo can show the agent finding a problem it wasn't told
      about, not just confirming one you pointed at.

**Done when:** you have at least one generated dbt test file in the repo that a real
data engineer would plausibly merge, traceable to a real agent run.

### Tier 2 — Polish (only if Tier 0 + Tier 1 are done with time to spare)
- [ ] Minimal web view (FastAPI + one HTML page) that streams the agent's tool
      calls live instead of a terminal log — makes for a better demo video, not
      functionally different from the CLI.
- [ ] A second scenario using the `healthcare` datapack's planted data-quality
      issues, to show the agent generalizes beyond one dataset shape.
- [ ] Slack-style notification stub (print-only, no real Slack integration needed)
      showing what a "next person inherits the knowledge" ping would look like.

**Cut this first if you're short on time.** None of it changes the judging story;
it only makes the demo shinier.

---

## 7. Repo layout

```
datahub-incident-copilot/
├── PROJECT_PLAN.md          # this file
├── README.md                 # quickstart
├── LICENSE                   # Apache-2.0, required by submission rules
├── requirements.txt
├── .env.example
├── .gitignore
├── src/datahub_agent/
│   ├── __init__.py
│   ├── mcp_bridge.py         # stdio connection + tool schema conversion
│   ├── agent.py               # tool-use loop + system-prompt playbook
│   ├── fix_generator.py       # Tier 1: incident summary -> dbt freshness test
│   └── cli.py                 # `diagnose` / `watch` commands
└── examples/
    ├── incident_reports/     # sample agent output (for judges who don't run it)
    └── generated_fixes/      # sample dbt tests generated from real incidents
```

---

## 8. Build order (time-boxed)

Adjust the hour counts to however much time is actually left — the order matters
more than the exact durations. Don't start Tier 1 until Tier 0's "done when" bar is
met and demoable.

1. **Environment (30–45 min).** Install Docker, `acryl-datahub`, `uv`. Run
   `datahub docker quickstart`, then `datahub datapack load nyc-taxi`. Confirm the
   UI loads at `localhost:9002` and you can see the taxi pipeline's lineage graph.
2. **Connectivity (30 min).** `pip install -r requirements.txt`, fill in `.env`,
   run `python -m datahub_agent.mcp_bridge` and confirm it lists ~15 tools.
3. **Core loop (2–3 hrs).** Implement/verify `agent.py`. Run
   `python -m datahub_agent.cli diagnose "..."` against the taxi pipeline. Iterate on
   the system prompt until the diagnosis is specific (real table names, real hop
   count) rather than generic.
4. **Write-back verification (30–45 min).** After a run, check the DataHub UI by
   hand: tag present? description updated? document saved under Shared? This is
   the single most judge-visible thing in the whole project — don't skip checking it.
5. **Stretch: fix generation (1–2 hrs, Tier 1).** Wire `fix_generator.py` to a real
   incident summary, save 2–3 outputs into `examples/generated_fixes/`.
6. **Packaging (1 hr).** README, `LICENSE` visible in GitHub's About section,
   text description, 2–3 minute demo video (see §9), push to a public repo.
7. **Buffer (whatever's left).** Re-run the whole flow once from a clean DataHub
   instance to make sure the "Provide a URL that gives judges easy access to test
   the functionality" requirement actually works for someone who isn't you.

---

## 9. Demo video shot list (keep it under 3 minutes)

1. (10s) One sentence on the problem: pipelines break silently, nobody writes down why.
2. (20s) Show the DataHub UI: the taxi pipeline, and the table that's currently stale —
   established *before* the agent touches anything, so judges see the "before" state.
3. (60–90s) Run `python -m datahub_agent.cli diagnose "..."` in a terminal, let the
   `-> calling <tool>(...)` lines play out on screen — this is your "technical
   execution" evidence, don't cut away from it.
4. (20s) Cut to the DataHub UI again: the new tag, the updated description, the saved
   incident document. This is the single most important shot in the video — it's the
   "Use of DataHub" bonus criterion, visually proven.
5. (20s) If Tier 1 is done: show the generated dbt freshness test file next to the
   real schema it was derived from.
6. (10s) Close on the repo README / one line on real-world usefulness.

---

## 10. Submission checklist (from the official rules — verify each before submitting)

- [ ] Public GitHub repo with all source, assets, and setup instructions needed to run it.
- [ ] `LICENSE` file (Apache-2.0), detectable in the repo's "About" section on GitHub.
- [ ] Project URL judges can use to test functionality (repo + clear local setup
      instructions satisfies this if you don't deploy a hosted instance).
- [ ] Text description: features, functionality, technologies, data used.
- [ ] Demo video, <3 minutes, public on YouTube or Vimeo, shows the project actually
      functioning (not just slides).
- [ ] `examples/` folder with sample generated outputs (incident reports, dbt tests)
      so judges can evaluate quality without running the code.
- [ ] Everything was newly built during the Submission Period — don't import
      pre-existing code from outside the hackathon window without disclosing it.
- [ ] Opt in to the Feedback Survey during submission for the separate $50×10 prize —
      low effort, separate prize pool, doesn't compete with your main submission.

**Bonus, optional:** if you hit a real bug, missing doc, or rough edge in
`mcp-server-datahub` or `datahub-skills` while building this, file an issue or a small
PR. It counts toward the "meaningful open-source contribution" bonus and costs you
almost nothing on top of work you're already doing.

---

## 11. Known risks / fallbacks

- **`uvx` not available in your environment** → fall back to
  `pip install mcp-server-datahub` and set `MCP_SERVER_COMMAND=python` /
  `MCP_SERVER_PACKAGE` args to `["-m", "mcp_server_datahub"]` in `.env` (check the
  installed package's actual entry point if this doesn't work out of the box).
- **Agent's diagnosis is too generic / hallucinated** → tighten the system prompt to
  require it quote specific URNs and hop counts it actually retrieved; consider
  lowering `temperature` or adding a "cite the exact tool output you're relying on"
  instruction.
- **Auth errors calling mutation tools** → confirm `TOOLS_IS_MUTATION_ENABLED=true`
  reached the subprocess (print `os.environ` inside `mcp_bridge.py` temporarily) and
  that your DataHub user/token has edit permissions on the target entity.
- **Running low on time** → cut Tier 2 entirely, then Tier 1's `watch` command, then
  Tier 1's fix generation last — the write-back loop in Tier 0 is non-negotiable,
  it's the entire judging story.