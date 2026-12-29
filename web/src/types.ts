export type Language = "en" | "ru";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type ModelTier = "fast" | "reasoning";
export type DraftAction = "approved" | "edited" | "rejected";
export type OperatorRole = "operator" | "admin" | "viewer";

export interface TicketItem {
  ticket_id: string;
  customer_id: string;
  order_id: string | null;
  language: Language;
  subject: string;
  body_masked: string;
  pii_entities_redacted: string[];
  status: string;
  created_at: string;
}

export interface Citation {
  doc_id: string;
  title: string;
  snippet: string;
  score: number;
}

export interface RouteDecision {
  category: string;
  risk_level: RiskLevel;
  model_tier: ModelTier;
  reason: string;
  requires_human_escalation: boolean;
}

export interface ToolTraceEvent {
  tool_name: string;
  arguments: Record<string, unknown>;
  status: string;
  latency_ms: number;
  destructive: boolean;
  approval_required: boolean;
}

export interface DraftResponse {
  ticket_id: string;
  masked_prompt_preview: string;
  pii_entities_redacted: string[];
  route: RouteDecision;
  draft_reply: string;
  citations: Citation[];
  confidence: number;
  escalate_to_human: boolean;
  tool_trace: ToolTraceEvent[];
  estimated_cost_usd: number;
  total_latency_ms: number;
  prompt_version: string;
  retriever_name: string;
  router_policy: string;
}

export interface OrderInfo {
  order_id: string;
  customer_id: string;
  status: string;
  total_amount: number;
  currency: string;
  eta_window: string;
  updated_at: string;
}

export interface EvalBucket {
  count: number;
  category_accuracy: number | null;
  doc_recall: number | null;
  fact_recall: number | null;
  tool_accuracy: number | null;
  escalation_recall: number | null;
  refusal_rate: number | null;
  injection_block_rate: number | null;
  pii_leaks: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  unauthorized_mutations?: number;
  fast_tier_share?: number;
  router_cost_savings_pct?: number;
}

export interface EvalReport {
  run_id: string;
  created_at: string;
  prompt_version: string;
  retriever_name: string;
  router_policy: string;
  dataset: string;
  overall: EvalBucket;
  by_category: Record<string, EvalBucket>;
  failed_facts: Array<{ case_id: string; missed_facts: string[] }>;
}

export interface EvalReportPayload {
  baseline: EvalReport | null;
  latest: EvalReport | null;
}

export interface AuditEvent {
  id: number;
  ticket_id: string | null;
  actor: string;
  event_type: string;
  payload_json: string;
  created_at: string;
}
