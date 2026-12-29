import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const MOCK_TICKETS = {
  count: 1,
  tickets: [
    {
      ticket_id: "T-005",
      customer_id: "C-102",
      order_id: "ORD-4002",
      language: "en",
      subject: "Duplicate charge refund request",
      body_masked: "I was billed twice for ORD-4002. Contact [EMAIL_1].",
      pii_entities_redacted: ["EMAIL:1"],
      status: "open",
      created_at: "2026-12-29T08:30:00Z",
    },
  ],
};

const MOCK_DRAFT = {
  ticket_id: "T-005",
  masked_prompt_preview: "Duplicate charge refund request\nI was billed twice. [EMAIL_1]",
  pii_entities_redacted: ["EMAIL:1"],
  route: {
    category: "billing_refund",
    risk_level: "high",
    model_tier: "reasoning",
    reason: "Financial/refund request requires human approval token.",
    requires_human_escalation: true,
  },
  draft_reply: "This refund request for order ORD-4002 has been drafted for human review.",
  citations: [
    {
      doc_id: "en:refunds_billing",
      title: "Refunds, Billing & Invoices Policy",
      snippet: "Every refund requires a single-use human approval token.",
      score: 9.4,
    },
  ],
  confidence: 0.55,
  escalate_to_human: true,
  tool_trace: [
    {
      tool_name: "issue_refund",
      arguments: { order_id: "ORD-4002" },
      status: "approval_required",
      latency_ms: 0.2,
      destructive: true,
      approval_required: true,
    },
  ],
  estimated_cost_usd: 0,
  total_latency_ms: 5.1,
  prompt_version: "v1",
  retriever_name: "bm25-keyword-v1",
  router_policy: "v1",
};

describe("Operator Copilot UI", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.startsWith("/api/tickets")) {
          return new Response(JSON.stringify(MOCK_TICKETS), { status: 200 });
        }
        if (url.startsWith("/api/triage/T-005")) {
          return new Response(JSON.stringify(MOCK_DRAFT), { status: 200 });
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }),
    );
  });

  it("renders ticket queue, masked PII tag, escalation banner, and approval action", async () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: /Support-Ticket AI Copilot/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Eval Report/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("T-005").length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText(/Human escalation required/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Review & Approve Refund/i })).toBeInTheDocument();
      expect(screen.getByText("en:refunds_billing")).toBeInTheDocument();
      expect(screen.getByText("[EMAIL_1]")).toBeInTheDocument();
    });
  });
});
