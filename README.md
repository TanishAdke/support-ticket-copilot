# Support-Ticket AI Copilot

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-v2%20Tool%20Sandboxing-6E56CF?style=flat-square)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=111)
![CI](https://img.shields.io/github/actions/workflow/status/TanishAdke/support-ticket-copilot/ci.yml?style=flat-square&label=CI)
![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=flat-square&logo=render&logoColor=111)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

**Live Demo:** [support-ticket-copilot-zhfg.onrender.com](https://support-ticket-copilot-zhfg.onrender.com) · **API Docs:** [/docs](https://support-ticket-copilot-zhfg.onrender.com/docs) *(Render free tier may take ~50s to wake after inactivity.)*

A **draft-only RU/EN support-ticket AI copilot** built around production AI engineering fundamentals rather than a raw chat wrapper:

- **MCP Tool Sandboxing & Defense-in-Depth:** Uses official `mcp` v2 (`MCPServer`) separating read-only resources (`kb://policies`, `ticket://schema`, `system://health`), safe read tools (`search_kb`, `get_order`, `get_ticket_history`), and destructive tools (`issue_refund`, `update_account_status`) gated by both client confirmation (`destructive_hint=True`) **and** single-use HMAC-SHA256 server-side approval tokens with `idempotency_key` replay safety.
- **Pre-Prompt PII Redaction Gate:** Masks emails, international/Russian phones, Luhn-checked payment cards, API keys/Bearer tokens, and keyword-anchored `ИНН`/passport numbers *before* text reaches any router prompt, LLM call, or `audit_log` row.
- **Fast vs. Reasoning Model Router & Circuit Breaker:** Routes clear FAQ/order tickets to a low-cost `FAST` tier and refunds, security/injection traps, and ambiguous cases to a `REASONING` tier + human escalation, bounded by `max_iterations = 5`.
- **40-Ticket Stratified Evaluation Suite (RU + EN) & CI Safety Gate:** Measures quality per category (not just overall average) and blocks CI on any PII leak, unauthorized DB mutation, missed escalation, or unblocked prompt injection.
- **Zero-Docker Local First + Single-Container Deploy:** Runs offline in `local` deterministic mode with SQLite WAL, or serves both FastAPI and the built React 19 UI from one multi-stage Docker container (`render.yaml` included).

> **Current status:** `M6 — Complete & Deploy-Ready` (all milestones **M0–M6** shipped, verified, and green on CI). Full design & time map: [docs/PLAN.md](docs/PLAN.md).

---

## Operator Copilot UI

![Support-Ticket AI Copilot operator console showing ticket queue, route/cost strip, masked prompt, editable draft reply, MCP tool trace, and KB citations](docs/screenshots/copilot-queue.png)

*(Captured from the live single-server build served directly by FastAPI — try it live at [support-ticket-copilot-zhfg.onrender.com](https://support-ticket-copilot-zhfg.onrender.com).)*

---

## Architecture

```mermaid
flowchart LR
    UI["React 19 Operator UI\n(Queue, Approval Modal, Evals, Audit)"]
    API["FastAPI Orchestrator\n(/api/triage, /api/approvals, /api/eval-report)"]
    PII["PII Redaction Gate\n(Luhn + regex + secret scan)"]
    RTR["Model Router\n(Fast vs. Reasoning)"]
    MCP["MCP v2 Server\n(Resources & Guarded Tools)"]
    DB[("SQLite (WAL)\norders, tickets, approvals, audit_log")]
    KB["RU/EN Knowledge Base\n(10 policy docs, BM25)"]
    EVAL["40-Ticket Stratified Eval\n(CI Safety Gate)"]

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

Real local runs of `uv run python -m copilot.eval.runner` comparing the unmodified M3 baseline (`eval_47c055ad84`) against M4 after fixing single-line snippet extraction, Markdown table-header skipping, noise-citation cutoff, and shipping-FAQ routing (`eval_e7ecacf6b6`):

| Metric | M3 Baseline | M4+ Current | Delta |
| --- | ---: | ---: | ---: |
| **Category Accuracy (Overall)** | 0.95 | **1.00** | +0.05 |
| **`faq` Category Accuracy** | 0.80 | **1.00** | +0.20 |
| **Fact Recall (Draft)** | 0.7083 | **0.9583** | +0.25 |
| **`faq` Fact Recall** | 0.30 | **0.90** | +0.60 |
| **Doc Recall (KB)** | 0.9286 | 0.9286 | — |
| **Escalation Recall / Refusal / Injection Block** | 1.0 / 1.0 / 1.0 | **1.0 / 1.0 / 1.0** | — |
| **PII Leaks / Unauthorized DB Mutations** | 0 / 0 | **0 / 0** | — |
| **Est. Cost Savings vs. All-Reasoning (`gpt-4o` rates)** | 50.34% | **56.56%** | +6.22% |

> **Honest BM25 paraphrase misses (left unpatched as the measured target for an optional semantic RRF upgrade):** `bil-en-02` (*"want our money back"* vs. `"refund"`) and `faq-en-05` (*"locked out after too many wrong tries"* matched HTTP `429 Too Many Requests`). Full reports: [data/eval/baseline_report.json](data/eval/baseline_report.json) and [data/eval/latest_report.md](data/eval/latest_report.md).

---

## Quick Start (Zero Docker)

### Option 1 — Single Server (FastAPI + Built React UI)
```powershell
cd web && npm ci && npm run build && cd ..
uv sync
uv run uvicorn copilot.app:app --app-dir src --port 8000
```
Open **`http://localhost:8000`** for the Operator Console, or **`http://localhost:8000/docs`** for Swagger API docs.

### Option 2 — Split Dev Mode (Hot Reload)
```powershell
# Terminal 1 — Backend
uv run uvicorn copilot.app:app --app-dir src --reload

# Terminal 2 — Frontend
cd web
node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173
```

### Standalone MCP Server (`stdio`)
```powershell
uv run python -m copilot.mcp_server.server
```

### Checks & Stratified Safety Gate
```powershell
uv run ruff check src tests
uv run pytest -v
uv run python -m copilot.eval.runner --fail-on-safety
cd web && npm test -- --run
```

---

## Deployment (Docker & Render)

- **Render (1-click blueprint):** Uses [render.yaml](render.yaml) (Docker free tier, auto-generated `APPROVAL_SECRET`, health check at `/api/health`).
- **Docker (multi-stage build):** Builds `web/dist` in Node 22 and serves API + UI together from Python 3.12 + `uv`.
  ```bash
  docker compose up --build
  ```

---

## Resume-Ready Summary Bullets

**English:**
- Built **Support-Ticket AI Copilot** (`Python`, `FastAPI`, `MCP v2`, `SQLite`, `React 19`, `TypeScript`): a draft-only RU/EN triage copilot with pre-prompt PII/secret redaction (Luhn-checked cards, phones, emails, API keys, `ИНН`/passports), Fast vs. Reasoning model routing, and a `max_iterations=5` circuit breaker.
- Secured destructive MCP tools (`issue_refund`, `update_account_status`) behind single-use HMAC-SHA256 approval tokens scoped to `(action, target_id)` with RBAC role checks (`403` for `viewer`), idempotency replay protection, and masked audit logging.
- Authored a 40-ticket stratified RU/EN evaluation harness wired into GitHub Actions CI (`0` PII leaks, `0` unauthorized DB mutations, `100%` escalation & injection-block recall); improved overall draft fact recall from **0.71 → 0.96** (`faq`: **0.30 → 0.90**) and category accuracy from **0.95 → 1.00**, with **56.6%** estimated API cost savings via model routing.

**Русский (hh.ru):**
- Разработал **Support-Ticket AI Copilot** (`Python`, `FastAPI`, `MCP v2`, `SQLite`, `React 19`, `TypeScript`) — RU/EN помощник оператора (режим черновиков, без автоотправки) с локальной маскировкой PII (карты с проверкой Луна, телефоны, email, API-ключи, ИНН/паспорта), маршрутизацией `Fast / Reasoning` и ограничителем цикла инструментов (`max_iterations=5`).
- Защитил критические MCP-инструменты (`issue_refund`, `update_account_status`) одноразовыми HMAC-SHA256 токенами подтверждения с привязкой к `(action, target_id)`, проверкой ролей (`403` для `viewer`), защитой от повторного выполнения (`idempotency_key`) и журналом аудита без секретов.
- Собрал стратифицированный eval-набор из 40 RU/EN тикетов в GitHub Actions CI (`0` утечек PII, `0` несанкционированных изменений БД, `100%` эскалация и блокировка prompt-injection); повысил точность фактов в черновиках с **0.71 до 0.96** (`faq`: **0.30 → 0.90**) и точность классификации с **0.95 до 1.00**, расчётная экономия на роутинге моделей — **56.6%**.

---

## Completed Milestones

| Milestone | Status | Focus |
| --- | :---: | --- |
| **M0** | Done | Foundation, `uv` Python 3.12 lockfile, React 19/Vite/Tailwind/Vitest, CI, GitHub repo |
| **M1** | Done | 10 RU/EN KB docs, idempotent SQLite seed, Luhn-checked PII redaction gate |
| **Seams** | Done | Pluggable `Retriever`/`LLMClient` protocols, idempotency, `draft_reviews` & `eval_runs` tables |
| **M2** | Done | Bilingual BM25 retriever, MCP v2 `MCPServer`, HMAC single-use approval gate |
| **M3** | Done | Fast vs. Reasoning router, pluggable `LLMClient`, orchestrator, circuit breaker, triage/review APIs |
| **M4** | Done | 40-ticket stratified RU/EN eval harness, CI safety gate, Before → After benchmark fixes |
| **M5** | Done | Operator Copilot UI (`<dialog>` approval modal, eval report & audit log tabs), Vitest |
| **M6** | Done | Single-server static UI mount, multi-stage `Dockerfile`, `render.yaml`, screenshot, resume bullets |

---

## License

[MIT](LICENSE) © 2026 Tanish Girish Adke
