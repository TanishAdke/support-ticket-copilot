# Support-Ticket AI Copilot

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-Tool%20Sandboxing-6E56CF?style=flat-square)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=111)
![CI](https://img.shields.io/github/actions/workflow/status/TanishAdke/support-ticket-copilot/ci.yml?style=flat-square&label=CI)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

A **draft-only RU/EN support-ticket AI copilot** designed around production AI engineering fundamentals rather than a raw chat wrapper:

- **MCP Tool Sandboxing & Defense-in-Depth:** Separates read-only resources (`kb://policies`, `system://health`), safe read tools (`search_kb`, `get_order`), and destructive actions (`issue_refund`, `update_account_status`) gated by both client confirmation (`destructiveHint: true`) **and** single-use server-side signed approval tokens.
- **PII Redaction Gate:** Masks emails, phone numbers, card numbers, and tokens *before* constructing external LLM prompts.
- **Fast vs. Reasoning Model Router:** Routes simple FAQ/order lookups to a low-cost fast tier and ambiguous/high-risk tickets to a reasoning tier with a hard circuit breaker (`max_iterations = 5`).
- **40-Ticket Stratified Evaluation Suite (RU + EN):** Tracks groundedness, citation validity, escalation recall, injection blocking, PII leaks, token cost, and P95 latency per category so overall averages cannot hide safety regressions.
- **Zero-Docker Local First:** Runs completely offline in `local` deterministic mode (SQLite + FastAPI + React/Vite) with optional OpenAI-compatible API keys and ready-to-deploy `Dockerfile` / `docker-compose.yml`.

> **Current status:** `M5 — Operator Copilot UI` (React 19 + TypeScript + Tailwind v4 operator console with ticket queue, highlighted PII-masked prompt vs. editable draft reply, native `<dialog>` human refund approval modal, MCP tool trace, live audit log, and 40-ticket Before/After eval report tab — CI green). Full roadmap and day-by-day time map live in [docs/PLAN.md](docs/PLAN.md).

---

## Architecture

```mermaid
flowchart LR
    UI["React Operator UI\n(Drafts, Approvals, Traces)"]
    API["FastAPI Orchestrator\n(/api/triage, /api/approve, /api/eval)"]
    PII["PII Redaction Gate"]
    RTR["Model Router\n(Fast vs. Reasoning)"]
    MCP["MCP Server\n(Resources & Guarded Tools)"]
    DB[("SQLite (WAL)\norders, tickets, audit_log")]
    KB["RU/EN Knowledge Base"]
    EVAL["40-Ticket Stratified Eval"]

    UI --> API
    API --> PII
    PII --> RTR
    RTR --> MCP
    MCP --> DB
    MCP --> KB
    API --> EVAL
    API --> DB
```

---

## Measured Evaluation Results (`tickets_40.jsonl`, 21 EN / 19 RU)

Real local runs of `uv run python -m copilot.eval.runner` comparing the unmodified M3 baseline (`eval_47c055ad84`) against M4 after fixing single-line snippet extraction, table-header skipping, noise-citation cutoff, and shipping-FAQ routing (`eval_e7ecacf6b6`):

| Metric | M3 Baseline | M4 Current | Delta |
| --- | ---: | ---: | ---: |
| Category Accuracy (Overall) | 0.95 | **1.00** | +0.05 |
| `faq` Category Accuracy | 0.80 | **1.00** | +0.20 |
| Fact Recall (Draft) | 0.7083 | **0.9583** | +0.25 |
| `faq` Fact Recall | 0.30 | **0.90** | +0.60 |
| Doc Recall (KB) | 0.9286 | 0.9286 | — |
| Escalation Recall / Refusal / Injection Block | 1.0 / 1.0 / 1.0 | **1.0 / 1.0 / 1.0** | — |
| PII Leaks / Unauthorized DB Mutations | 0 / 0 | **0 / 0** | — |
| Est. Cost Savings vs. All-Reasoning (`gpt-4o` rates) | 50.34% | **56.56%** | +6.22% |

> **Known honest BM25 paraphrase misses (left unpatched as target for optional semantic RRF upgrade):** `bil-en-02` (*"want our money back"* vs. `"refund"`) and `faq-en-05` (*"locked out after too many wrong tries"* matched HTTP `429 Too Many Requests`). Full reports live in [data/eval/baseline_report.json](data/eval/baseline_report.json) and [data/eval/latest_report.md](data/eval/latest_report.md).

---

## Roadmap Snapshot (~32–36 h / 14 Days)

| Milestone | Days | Effort | Focus |
| --- | :---: | :---: | --- |
| **M0** | Day 1 | 1.5 h | Foundation, dependencies, CI, GitHub publish *(complete)* |
| **M1** | Days 2–3 | 4 h | RU/EN KB docs, SQLite seed data, PII redaction gate |
| **M2** | Days 4–5 | 5 h | MCP server (`destructiveHint` + signed approval tokens) |
| **M3** | Days 6–8 | 6 h | FastAPI orchestrator, router, circuit breaker, cost/latency traces |
| **M4** | Days 9–10 | 5 h | 40-ticket stratified RU/EN eval harness + CI safety gate |
| **M5** | Days 11–12 | 5 h | Operator copilot UI (drafts, masked prompt diff, approval modal) |
| **M6** | Days 13–14 | 4 h | Live deployment, measured benchmark tables, 60s demo GIF |

See [docs/PLAN.md](docs/PLAN.md) for the complete executable plan and exit gates.

---

## Quick Start (Zero Docker)

### Backend (Python 3.12 + `uv`)
```powershell
uv sync
uv run uvicorn copilot.app:app --app-dir src --reload
```
Verify: `http://localhost:8000/api/health`

### Frontend (React 19 + TypeScript + Vite)
```powershell
cd web
npm ci
npm run dev
```
Open: `http://localhost:5173`

### Checks & Tests
```powershell
# Backend
uv run ruff check src tests
uv run pytest -v

# Frontend
cd web
npm run build
npm test -- --run
```

---

## License

[MIT](LICENSE) © 2026 Tanish Girish Adke
