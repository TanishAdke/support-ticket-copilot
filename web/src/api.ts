import type {
  AuditEvent,
  DraftAction,
  DraftResponse,
  EvalReportPayload,
  OperatorRole,
  OrderInfo,
  TicketItem,
} from "./types";

async function jsonOrThrow<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const err = (await resp.json()) as { detail?: string | { message?: string; code?: string } };
      if (typeof err.detail === "string") {
        message = err.detail;
      } else if (err.detail?.message) {
        message = err.detail.code ? `[${err.detail.code}] ${err.detail.message}` : err.detail.message;
      }
    } catch {
      // keep fallback HTTP error text
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

export async function fetchTickets(language?: "en" | "ru"): Promise<TicketItem[]> {
  const qs = language ? `?language=${language}` : "";
  const data = await jsonOrThrow<{ tickets: TicketItem[] }>(await fetch(`/api/tickets${qs}`));
  return data.tickets;
}

export async function runTriage(ticketId: string): Promise<DraftResponse> {
  return jsonOrThrow<DraftResponse>(
    await fetch(`/api/triage/${encodeURIComponent(ticketId)}`, { method: "POST" }),
  );
}

export async function submitReview(payload: {
  ticket_id: string;
  draft_text: string;
  final_text: string;
  action: DraftAction;
  operator_id: string;
  prompt_version: string;
}): Promise<{ review_id: number; action: string }> {
  return jsonOrThrow(
    await fetch("/api/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function fetchOrder(orderId: string): Promise<OrderInfo | null> {
  const data = await jsonOrThrow<{ found: boolean; order?: OrderInfo }>(
    await fetch(`/api/orders/${encodeURIComponent(orderId)}`),
  );
  return data.found && data.order ? data.order : null;
}

export async function issueApprovalToken(payload: {
  action: string;
  target_id: string;
  reason: string;
  operator_id: string;
  operator_role: OperatorRole;
  idempotency_key: string;
}): Promise<{ token_id: string; approval_token: string; expires_at: string }> {
  return jsonOrThrow(
    await fetch("/api/approvals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function executeRefund(payload: {
  order_id: string;
  amount: number;
  reason: string;
  approval_token: string;
  idempotency_key: string;
}): Promise<{
  status: string;
  order_id: string;
  amount: number;
  currency: string;
  token_id: string;
  approved_by: string;
  idempotent_replay: boolean;
}> {
  return jsonOrThrow(
    await fetch("/api/actions/issue-refund", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function fetchEvalReport(): Promise<EvalReportPayload> {
  return jsonOrThrow<EvalReportPayload>(await fetch("/api/eval-report"));
}

export async function fetchAuditLog(limit = 40): Promise<AuditEvent[]> {
  const data = await jsonOrThrow<{ events: AuditEvent[] }>(
    await fetch(`/api/audit-log?limit=${limit}`),
  );
  return data.events;
}
