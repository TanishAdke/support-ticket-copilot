import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Coins,
  Lock,
  Play,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import {
  fetchAuditLog,
  fetchEvalReport,
  fetchTickets,
  runTriage,
  submitReview,
} from "./api";
import { ApprovalDialog } from "./components/ApprovalDialog";
import { AuditTab } from "./components/AuditTab";
import { EvalTab } from "./components/EvalTab";
import type {
  AuditEvent,
  DraftAction,
  DraftResponse,
  EvalReportPayload,
  RiskLevel,
  TicketItem,
} from "./types";

type ActiveTab = "queue" | "eval" | "audit";
type LangFilter = "all" | "en" | "ru";

const RISK_STYLES: Record<RiskLevel, string> = {
  low: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  medium: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  high: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  critical: "border-red-500/40 bg-red-500/15 text-red-300",
};

function renderMaskedText(text: string) {
  const parts = text.split(/(\[(?:EMAIL|PHONE|CARD|API_KEY|INN|PASSPORT)_\d+\])/g);
  return parts.map((part, idx) =>
    part.startsWith("[") && part.endsWith("]") ? (
      <mark
        key={idx}
        className="rounded bg-amber-500/20 px-1 py-0.5 font-mono text-xs text-amber-300"
      >
        {part}
      </mark>
    ) : (
      <span key={idx}>{part}</span>
    ),
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("queue");
  const [langFilter, setLangFilter] = useState<LangFilter>("all");

  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [ticketsLoading, setTicketsLoading] = useState(true);
  const [ticketsError, setTicketsError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [editedReply, setEditedReply] = useState("");
  const [triaging, setTriaging] = useState(false);
  const [triageError, setTriageError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const [approvalOrderId, setApprovalOrderId] = useState<string | null>(null);

  const [evalData, setEvalData] = useState<EvalReportPayload | null>(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);

  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const loadTickets = useCallback(async (filter: LangFilter) => {
    setTicketsLoading(true);
    setTicketsError(null);
    try {
      const items = await fetchTickets(filter === "all" ? undefined : filter);
      setTickets(items);
      if (items.length > 0) {
        setSelectedId((prev) =>
          prev && items.some((t) => t.ticket_id === prev) ? prev : items[0].ticket_id,
        );
      } else {
        setSelectedId(null);
      }
    } catch (err) {
      setTicketsError(err instanceof Error ? err.message : "Could not load tickets");
    } finally {
      setTicketsLoading(false);
    }
  }, []);

  const executeTriage = useCallback(async (ticketId: string) => {
    setTriaging(true);
    setTriageError(null);
    setBanner(null);
    try {
      const result = await runTriage(ticketId);
      setDraft(result);
      setEditedReply(result.draft_reply);
    } catch (err) {
      setTriageError(err instanceof Error ? err.message : "Triage failed");
      setDraft(null);
    } finally {
      setTriaging(false);
    }
  }, []);

  const loadEval = useCallback(async () => {
    setEvalLoading(true);
    setEvalError(null);
    try {
      setEvalData(await fetchEvalReport());
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : "Could not load eval report");
    } finally {
      setEvalLoading(false);
    }
  }, []);

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    setAuditError(null);
    try {
      setAuditEvents(await fetchAuditLog(40));
    } catch (err) {
      setAuditError(err instanceof Error ? err.message : "Could not load audit log");
    } finally {
      setAuditLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTickets(langFilter);
  }, [langFilter, loadTickets]);

  useEffect(() => {
    if (selectedId) {
      void executeTriage(selectedId);
    }
  }, [selectedId, executeTriage]);

  useEffect(() => {
    if (activeTab === "eval" && !evalData) void loadEval();
    if (activeTab === "audit") void loadAudit();
  }, [activeTab, evalData, loadEval, loadAudit]);

  const handleReview = async (action: DraftAction) => {
    if (!draft) return;
    try {
      await submitReview({
        ticket_id: draft.ticket_id,
        draft_text: draft.draft_reply,
        final_text: editedReply,
        action,
        operator_id: "operator-ui",
        prompt_version: draft.prompt_version,
      });
      setBanner(`Saved operator decision: ${action} (${draft.ticket_id})`);
    } catch (err) {
      setTriageError(err instanceof Error ? err.message : "Failed to save review");
    }
  };

  const selectedTicket = tickets.find((t) => t.ticket_id === selectedId) ?? null;
  const refundStep = draft?.tool_trace.find(
    (ev) => ev.tool_name === "issue_refund" && ev.approval_required && ev.destructive,
  );
  const refundOrderId =
    (typeof refundStep?.arguments?.order_id === "string" ? refundStep.arguments.order_id : null) ??
    selectedTicket?.order_id ??
    null;

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <header className="border-b border-zinc-800 bg-zinc-950/95">
        <div className="mx-auto max-w-7xl px-4 pt-5 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-emerald-500/30 bg-emerald-500/10">
                <Bot className="h-5 w-5 text-emerald-400" aria-hidden="true" />
              </div>
              <div>
                <h1 className="text-lg font-semibold tracking-tight sm:text-xl">
                  Support-Ticket AI Copilot
                </h1>
                <p className="text-xs text-zinc-400">
                  Draft-only · PII Redaction · MCP Tool Sandboxing · Stratified Evals
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Zero Auto-Send
            </span>
          </div>

          <div
            role="tablist"
            aria-label="Operator console views"
            className="flex gap-1 overflow-x-auto"
          >
            {(
              [
                { id: "queue", label: "Copilot Queue" },
                { id: "eval", label: "Eval Report (40 Tickets)" },
                { id: "audit", label: "Audit Log" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id)}
                className="shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium text-zinc-400 transition-colors hover:text-zinc-100 aria-selected:text-emerald-300"
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <div role="tabpanel" aria-labelledby="tab-queue" hidden={activeTab !== "queue"}>
          <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
            {/* Left Ticket Queue */}
            <aside className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-3">
              <div className="mb-3 flex items-center justify-between gap-2 px-1">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">
                  Tickets ({tickets.length})
                </h2>
                <div className="flex gap-1">
                  {(["all", "en", "ru"] as const).map((code) => (
                    <button
                      key={code}
                      type="button"
                      onClick={() => setLangFilter(code)}
                      className={`rounded-md px-2 py-0.5 text-xs font-medium uppercase ${
                        langFilter === code
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-zinc-800 text-zinc-400 hover:text-zinc-200"
                      }`}
                    >
                      {code}
                    </button>
                  ))}
                </div>
              </div>

              {ticketsLoading && (
                <p className="px-2 py-6 text-sm text-zinc-400">Loading tickets...</p>
              )}
              {ticketsError && (
                <p className="px-2 py-4 text-sm text-red-400">{ticketsError}</p>
              )}

              <ul className="space-y-1.5">
                {tickets.map((ticket) => {
                  const isSelected = ticket.ticket_id === selectedId;
                  return (
                    <li key={ticket.ticket_id}>
                      <button
                        type="button"
                        onClick={() => setSelectedId(ticket.ticket_id)}
                        className={`w-full rounded-xl border p-3 text-left transition-colors ${
                          isSelected
                            ? "border-emerald-500/50 bg-emerald-500/10"
                            : "border-transparent bg-zinc-900/60 hover:border-zinc-700"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-xs font-semibold text-zinc-200">
                            {ticket.ticket_id}
                          </span>
                          <div className="flex items-center gap-1">
                            {ticket.pii_entities_redacted.length > 0 && (
                              <span
                                className="inline-flex items-center gap-0.5 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-300"
                                title={`Redacted: ${ticket.pii_entities_redacted.join(", ")}`}
                              >
                                <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                                PII
                              </span>
                            )}
                            <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-zinc-400">
                              {ticket.language}
                            </span>
                          </div>
                        </div>
                        <p className="mt-1 line-clamp-1 text-sm font-medium text-zinc-100">
                          {ticket.subject}
                        </p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </aside>

            {/* Right Copilot Workspace */}
            <section className="min-w-0 space-y-4">
              {selectedTicket && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-zinc-400">
                        {selectedTicket.ticket_id}
                      </span>
                      <h2 className="text-base font-semibold text-zinc-100">
                        {selectedTicket.subject}
                      </h2>
                    </div>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      Customer {selectedTicket.customer_id}
                      {selectedTicket.order_id ? ` · Order ${selectedTicket.order_id}` : ""}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={triaging}
                    onClick={() => void executeTriage(selectedTicket.ticket_id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-emerald-400 disabled:opacity-60"
                  >
                    <Play className="h-3.5 w-3.5" aria-hidden="true" />
                    {triaging ? "Triaging..." : "Re-run Triage"}
                  </button>
                </div>
              )}

              {triageError && (
                <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">
                  {triageError}
                </div>
              )}

              {banner && (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
                  <span>{banner}</span>
                </div>
              )}

              {draft && (
                <>
                  {/* Route / Model Tier / Cost Strip */}
                  <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-3 text-xs">
                    <span className="rounded-md border border-zinc-700 bg-zinc-800 px-2.5 py-1 font-mono text-zinc-200">
                      {draft.route.category}
                    </span>
                    <span
                      className={`rounded-md border px-2.5 py-1 font-medium uppercase ${
                        RISK_STYLES[draft.route.risk_level]
                      }`}
                    >
                      {draft.route.risk_level} risk
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 font-mono uppercase text-zinc-200">
                      <Sparkles className="h-3 w-3 text-violet-400" aria-hidden="true" />
                      {draft.route.model_tier}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1 text-zinc-300">
                      conf {Math.round(draft.confidence * 100)}%
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1 font-mono text-zinc-400">
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      {draft.total_latency_ms} ms
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1 font-mono text-zinc-400">
                      <Coins className="h-3 w-3" aria-hidden="true" />$
                      {draft.estimated_cost_usd.toFixed(6)}
                    </span>
                  </div>

                  {/* Escalation / Destructive Action Gate */}
                  {draft.escalate_to_human && (
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4">
                      <div className="flex items-start gap-2.5">
                        <AlertTriangle
                          className="mt-0.5 h-5 w-5 shrink-0 text-amber-400"
                          aria-hidden="true"
                        />
                        <div>
                          <p className="text-sm font-medium text-amber-200">
                            Human escalation required
                          </p>
                          <p className="text-xs text-amber-100/80">{draft.route.reason}</p>
                        </div>
                      </div>
                      {refundStep && refundOrderId && (
                        <button
                          type="button"
                          onClick={() => setApprovalOrderId(refundOrderId)}
                          className="shrink-0 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400"
                        >
                          Review & Approve Refund ({refundOrderId})
                        </button>
                      )}
                    </div>
                  )}

                  {/* Masked Prompt vs Editable Draft */}
                  <div className="grid gap-4 xl:grid-cols-2">
                    <article className="min-w-0 space-y-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-4">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">
                          Masked Prompt (Safe for LLM)
                        </h3>
                        {draft.pii_entities_redacted.length > 0 ? (
                          <span className="rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                            {draft.pii_entities_redacted.length} redacted
                          </span>
                        ) : (
                          <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-400">
                            No PII detected
                          </span>
                        )}
                      </div>
                      <div className="whitespace-pre-wrap rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-sm leading-relaxed text-zinc-200">
                        {renderMaskedText(draft.masked_prompt_preview)}
                      </div>
                    </article>

                    <article className="min-w-0 space-y-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-4">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">
                          Operator Draft Reply (Editable)
                        </h3>
                        <span className="font-mono text-[10px] text-zinc-500">
                          {draft.retriever_name} · {draft.prompt_version}
                        </span>
                      </div>
                      <textarea
                        rows={4}
                        value={editedReply}
                        onChange={(e) => setEditedReply(e.target.value)}
                        aria-label="Editable draft reply"
                        className="w-full rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-sm leading-relaxed text-zinc-100 focus:border-emerald-400 focus:outline-none"
                      />
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => void handleReview("approved")}
                          className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-emerald-400"
                        >
                          Approve Draft
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleReview("edited")}
                          className="rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-100 hover:bg-zinc-700"
                        >
                          Save Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleReview("rejected")}
                          className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-1.5 text-xs font-medium text-red-300 hover:bg-red-500/20"
                        >
                          Reject
                        </button>
                      </div>
                    </article>
                  </div>

                  {/* Tool Trace & Citations */}
                  <div className="grid gap-4 xl:grid-cols-2">
                    <article className="min-w-0 space-y-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-4">
                      <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-zinc-400">
                        <Wrench className="h-3.5 w-3.5" aria-hidden="true" />
                        MCP Tool Trace ({draft.tool_trace.length})
                      </h3>
                      <ol className="space-y-2">
                        {draft.tool_trace.map((ev, idx) => (
                          <li
                            key={`${ev.tool_name}-${idx}`}
                            className="flex items-start justify-between gap-2 rounded-xl border border-zinc-800 bg-zinc-950 p-2.5 text-xs"
                          >
                            <div>
                              <span className="font-mono font-semibold text-zinc-100">
                                {ev.tool_name}
                              </span>
                              <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                                {JSON.stringify(ev.arguments)}
                              </p>
                            </div>
                            <div className="flex shrink-0 flex-col items-end gap-1">
                              <span
                                className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                                  ev.status === "ok"
                                    ? "bg-emerald-500/15 text-emerald-300"
                                    : ev.status === "blocked" || ev.status === "approval_required"
                                      ? "bg-amber-500/20 text-amber-300"
                                      : "bg-zinc-800 text-zinc-400"
                                }`}
                              >
                                {ev.status}
                              </span>
                              <span className="font-mono text-[10px] text-zinc-500">
                                {ev.latency_ms} ms
                              </span>
                            </div>
                          </li>
                        ))}
                      </ol>
                    </article>

                    <article className="min-w-0 space-y-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-4">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">
                        KB Citations ({draft.citations.length})
                      </h3>
                      {draft.citations.length === 0 ? (
                        <p className="rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-xs text-zinc-500">
                          No verified policy citations matched above threshold.
                        </p>
                      ) : (
                        <ul className="space-y-2">
                          {draft.citations.map((cit) => (
                            <li
                              key={cit.doc_id}
                              className="rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono font-medium text-emerald-300">
                                  {cit.doc_id}
                                </span>
                                <span className="font-mono text-[10px] text-zinc-500">
                                  score {cit.score}
                                </span>
                              </div>
                              <p className="mt-1 font-medium text-zinc-200">{cit.title}</p>
                              <p className="mt-1 leading-relaxed text-zinc-400">{cit.snippet}</p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </article>
                  </div>
                </>
              )}
            </section>
          </div>
        </div>

        <div role="tabpanel" aria-labelledby="tab-eval" hidden={activeTab !== "eval"}>
          <EvalTab data={evalData} loading={evalLoading} error={evalError} />
        </div>

        <div role="tabpanel" aria-labelledby="tab-audit" hidden={activeTab !== "audit"}>
          <AuditTab
            events={auditEvents}
            loading={auditLoading}
            error={auditError}
            onRefresh={() => void loadAudit()}
          />
        </div>
      </main>

      {approvalOrderId && (
        <ApprovalDialog
          open={Boolean(approvalOrderId)}
          orderId={approvalOrderId}
          onClose={() => setApprovalOrderId(null)}
          onExecuted={(msg) => {
            setBanner(msg);
            void loadAudit();
          }}
        />
      )}
    </div>
  );
}
