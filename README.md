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

> **Current status:** `M3 — Orchestrator, Router & Traces` (PII-masked triage pipeline, Fast vs. Reasoning complexity router, bounded tool loop with `max_iterations` circuit breaker, pluggable `LLMClient` with offline deterministic mode, `/api/triage` & `/api/reviews`, CI green). Full roadmap and day-by-day time map live in [docs/PLAN.md](docs/PLAN.md).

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
