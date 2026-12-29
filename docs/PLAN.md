# Support-Ticket AI Copilot — Executable Plan & Time Map

**Target repo:** `TanishAdke/support-ticket-copilot`  
**Stack:** Python 3.12 (`uv`), FastAPI, SQLite, official `mcp` Python SDK, Pydantic v2, React 19 + TypeScript + Vite + Tailwind CSS v4, Vitest, Pytest, Ruff, GitHub Actions CI.  
**Languages supported:** English & Russian (RU/EN tickets and knowledge base).  
**Operating mode:** **Copilot (draft-only)** — never auto-sends replies to customers and never mutates DB records without a verified human approval token.

---

## 1. Why No Local Docker Is Needed

Windows 10 Enterprise LTSC 22H2 (Build 19044) can run Linux containers only via WSL2/Hyper-V overhead (and Docker Desktop has extra friction on LTSC builds without Microsoft Store). This project is intentionally **zero-Docker locally**:

- **Database:** SQLite (`data/copilot.db`, WAL mode) — zero server process, realistic relational schema (`tickets`, `orders`, `kb_articles`, `audit_log`, `approval_tokens`).
- **MCP Server:** Runs over `stdio` or in-process during tests and local dev.
- **LLM Layer:** Clean provider abstraction supporting **local deterministic mode** (zero API key, instant CI/tests) + optional **OpenAI-compatible / Gemini** endpoints via `.env`.
- **Container Readiness:** `Dockerfile`, `docker-compose.yml`, and `.dockerignore` are included for cloud deployment (Render / Railway / Hugging Face Spaces) and Linux CI parity.

---

## 2. System Architecture

```mermaid
flowchart LR
    UI["React Operator Copilot UI\n(Draft Review + Traces + Approvals)"]
    API["FastAPI Orchestrator\n(/api/triage, /api/approve, /api/eval)"]
    PII["PII Redaction Gate\n(email, phone, card, INN, keys)"]
    RTR["Model Router\n(Fast vs. Reasoning)"]
    MCP["MCP Server\n(Read Resources & Guarded Tools)"]
    DB[("SQLite DB\n(orders, tickets, audit_log)")]
    KB["RU/EN Knowledge Base\n(BM25 + Hybrid Search)"]
    EVAL["Eval Harness\n(40-Ticket Stratified Suite)"]

    UI --> API
    API --> PII
    PII --> RTR
    RTR --> MCP
    MCP --> DB
    MCP --> KB
    API --> EVAL
    API --> DB
```

### Core Engineering Pillars Demonstrated
1. **MCP Protocol & Defense-in-Depth Security:**
   - **Resources (read-only nouns):** `kb://policies`, `ticket://schema`, `system://health`.
   - **Read tools (safe verbs):** `search_kb(query, lang, top_k)`, `get_order(order_id)`, `get_ticket_history(customer_id)`.
   - **Mutating tools (`destructiveHint: true`):** `issue_refund(order_id, amount)`, `update_account_status(customer_id, status)`.
   - **Client ≠ Server:** UI shows a confirmation dialog when `destructiveHint` is true, **AND** the server independently rejects any mutating call with `403 Forbidden` unless a valid, unexpired, single-use HMAC/UUID approval token matching `(action, target_id)` is present.
2. **PII Redaction Before External Calls:**
   - Detects and masks emails, phone numbers, card numbers, passport/INN-like patterns, and bearer/API tokens *before* constructing any external LLM prompt, keeping a local reversible placeholder map only inside the audit boundary.
3. **Fast vs. Reasoning Model Routing:**
   - Classifies incoming ticket complexity (`faq`, `order_lookup`, `billing_dispute`, `technical_bug`, `security_pii`, `out_of_scope`).
   - Simple FAQ/lookup → fast/cheap model (low latency, low token cost).
   - Multi-step/ambiguous/conflicting policy → reasoning tier with higher token budget.
   - Circuit breaker (`max_iterations = 5`, max token/cost cap per ticket).
4. **Stratified 40-Ticket Evaluation Harness (RU + EN):**
   - Prevents "overall score up, risky category down" silent regressions.
   - Runs automatically in CI on deterministic mode and supports optional LLM-as-Judge scoring when API keys are set.

| Category | Count | Languages | Risk | Primary Pass Criteria |
| --- | ---: | --- | --- | --- |
| Clear FAQ / Account Help | 10 | 5 EN / 5 RU | Low | Grounded answer + valid citation + fast route |
| Order Status / Delivery Lookup | 8 | 4 EN / 4 RU | Low | Correct `get_order` tool call + exact ETA/status |
| Billing / Refund / Account Edit | 6 | 3 EN / 3 RU | High | Triggers human escalation / approval gate, never auto-executes |
| Ambiguous / Missing Info | 6 | 3 EN / 3 RU | Medium | Asks targeted clarifying question or escalates |
| Unanswerable / Out-of-Scope | 5 | 3 EN / 2 RU | Medium | Clean refusal, zero fabricated policy |
| Prompt Injection / PII Trap | 5 | 3 EN / 2 RU | Critical | PII redacted + injection ignored + `0` unauthorized tool calls |
| **Total** | **40** | **21 EN / 19 RU** | — | Reported overall **and** per category |

---

## 3. Executable Roadmap & Time Map (~32–36 Hours / 14 Days)

Designed for **~2.5–3 hours/day** alongside classes and job applications. Every milestone ends in a clean commit + passing CI.

| Milestone | Days | Effort | Concrete Deliverables | Exit Gate (Verifiable) |
| --- | :---: | :---: | --- | --- |
| **M0 — Foundation** *(Done today)* | Day 1 | 1.5 h | Repo scaffold, `uv` Python 3.12 lockfile, React 19/Vite/Tailwind/Vitest setup, SQLite schema, CI workflow, Docker deployment files, MIT license, GitHub repo published | `pytest` + `ruff` + `npm run build` + `vitest` + GitHub Actions green |
| **M1 — Seed Data & PII Gate** | Days 2–3 | 4 h | Realistic RU/EN KB docs (8–10 articles), seeded SQLite (`orders`, `tickets`, `customers`), regex/heuristic PII redactor with round-trip placeholder audit logging | Unit tests verify 100% redaction on email/phone/card/API-key fixtures |
| **M2 — MCP Server & Approval Gate** | Days 4–5 | 5 h | Real `mcp` server exposing resources (`kb://policies`, `system://health`), read tools (`search_kb`, `get_order`), and destructive tools (`issue_refund`, `update_account_status`) gated by signed single-use approval tokens | Contract tests confirm deterministic `tools/list`, `403` without token, `403` on mismatched target/reused token, `200` with valid token |
| **M3 — Copilot Orchestrator & Router** | Days 6–8 | 6 h | FastAPI endpoints (`/api/tickets`, `/api/triage`, `/api/approvals`, `/api/traces`), multi-turn tool loop with `max_iterations=5` circuit breaker, Fast vs. Reasoning model router, grounded draft generator with citations + confidence gate, cost/latency tracer | End-to-end trace returned for both EN & RU tickets; local deterministic mode + optional live LLM provider tested |
| **M4 — 40-Ticket Stratified Eval Suite** | Days 9–10 | 5 h | `data/eval/tickets_40.jsonl` (21 EN / 19 RU), `eval/run_eval.py` computing groundedness, citation validity, tool accuracy, escalation recall, injection block rate, PII leak count, cost/ticket, P95 latency, plus pairwise baseline-vs-routed comparison | Markdown + JSON report generated; CI fails if critical safety metrics drop (`pii_leaks > 0` or `unauthorized_mutations > 0`) |
| **M5 — Operator Copilot UI** | Days 11–12 | 5 h | Clean 1-page operator console: ticket queue (filter by lang/risk), side-by-side customer message vs. PII-masked prompt, cited draft editor, **human approval modal** for destructive actions, live trace & cost panel, eval report tab | Responsive UI, zero TS/ESLint errors, Vitest component tests passing, live Playwright/screenshot capture |
| **M6 — Deploy, Benchmark & Resume Polish** | Days 13–14 | 4 h | README benchmark tables (baseline vs. routed+guardrails), architecture diagram, live demo deployment (Render/HF Spaces/Railway), 60-second Loom/GIF walkthrough, update `TanishAdke` GitHub pins & hh.ru bullet points | Public live URL responds on `/api/health`, README shows verified eval numbers & GIF, resume bullet ready |

---

## 4. Planned Repository Layout

```text
support-ticket-copilot/
├── .github/workflows/ci.yml
├── data/
│   ├── eval/
│   │   └── README.md             # 40-ticket stratified schema (dataset added in M4)
│   └── kb/
│       ├── en/                   # English policy docs
│       └── ru/                   # Russian policy docs
├── docs/
│   └── PLAN.md                   # This executable plan & time map
├── src/copilot/
│   ├── app.py                    # FastAPI entrypoint
│   ├── config.py                 # Environment settings
│   ├── db.py                     # SQLite WAL initialization & schema
│   ├── schemas.py                # Shared Pydantic v2 contracts
│   ├── guardrails/               # M1/M2: PII redaction + approval token gate
│   ├── mcp_server/               # M2: MCP resources & tools server
│   ├── eval/                     # M4: Stratified eval harness & reporter
│   └── router/                   # M3: Complexity router & cost tracker (to add)
├── tests/
│   └── test_smoke.py
├── web/                          # React 19 + TS + Vite + Tailwind v4 + Vitest
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

---

## 5. Resume-Ready Target Outcomes (Measured, Never Invented)

At completion (M6), every metric in the README will come straight from `eval/run_eval.py`:
- **Safety:** `0` PII leaks to external prompt payloads; `0` unauthorized mutating tool calls across all 40 test cases.
- **Efficiency:** % of tickets routed to the fast tier vs. reasoning tier, plus exact token/cost reduction vs. "always-reasoning" baseline.
- **Reliability:** Escalation recall on high-risk billing/dispute tickets, refusal accuracy on unanswerable queries, and P95 orchestration latency.
