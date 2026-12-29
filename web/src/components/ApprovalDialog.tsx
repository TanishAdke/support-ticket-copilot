import { useEffect, useId, useRef, useState } from "react";
import { ShieldAlert, CheckCircle2, XCircle } from "lucide-react";
import { executeRefund, fetchOrder, issueApprovalToken } from "../api";
import type { OperatorRole, OrderInfo } from "../types";

interface ApprovalDialogProps {
  open: boolean;
  orderId: string;
  onClose: () => void;
  onExecuted: (message: string) => void;
}

export function ApprovalDialog({ open, orderId, onClose, onExecuted }: ApprovalDialogProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);

  const [order, setOrder] = useState<OrderInfo | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("Duplicate payment verified by operator");
  const [role, setRole] = useState<OperatorRole>("operator");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      setError(null);
      setReceipt(null);
      if (!dialog.open) {
        dialog.showModal();
      }
      fetchOrder(orderId)
        .then((info) => {
          setOrder(info);
          if (info) setAmount(String(info.total_amount));
        })
        .catch(() => setOrder(null));
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open, orderId]);

  const handleClose = () => {
    const dialog = dialogRef.current;
    if (dialog) dialog.returnValue = "";
    onClose();
  };

  const handleApproveAndExecute = async () => {
    setBusy(true);
    setError(null);
    setReceipt(null);
    const idempotencyKey = `ui-refund-${orderId}-${Date.now()}`;
    try {
      const issued = await issueApprovalToken({
        action: "issue_refund",
        target_id: orderId,
        reason,
        operator_id: "operator-ui",
        operator_role: role,
        idempotency_key: idempotencyKey,
      });
      const result = await executeRefund({
        order_id: orderId,
        amount: Number(amount),
        reason,
        approval_token: issued.approval_token,
        idempotency_key: idempotencyKey,
      });
      const msg = `Approved & executed: ${result.order_id} (${result.amount} ${result.currency}) · token ${result.token_id}`;
      setReceipt(msg);
      onExecuted(msg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={handleClose}
      className="m-auto w-full max-w-lg rounded-2xl border border-zinc-700 bg-zinc-900 p-6 text-zinc-100 shadow-2xl"
    >
      <div className="space-y-4">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0 text-amber-400" aria-hidden="true" />
          <div>
            <h1 id={titleId} className="text-lg font-semibold">
              Confirm destructive action: issue_refund
            </h1>
            <p className="mt-1 text-sm text-zinc-400">
              MCP <code className="text-amber-300">destructive_hint=true</code> triggers this UX
              check, and the server independently verifies a single-use HMAC approval token.
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-3 text-sm">
          <div className="flex flex-wrap justify-between gap-2">
            <span className="text-zinc-400">Target order</span>
            <span className="font-mono font-medium text-zinc-100">{orderId}</span>
          </div>
          {order && (
            <div className="mt-1.5 flex flex-wrap justify-between gap-2">
              <span className="text-zinc-400">Current DB state</span>
              <span className="font-mono text-emerald-300">
                {order.status} · {order.total_amount} {order.currency}
              </span>
            </div>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block space-y-1 text-sm">
            <span className="text-zinc-300">Refund amount</span>
            <input
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100 focus:border-emerald-400 focus:outline-none"
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span className="text-zinc-300">Operator role (test RBAC)</span>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as OperatorRole)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100 focus:border-emerald-400 focus:outline-none"
            >
              <option value="operator">operator (allowed)</option>
              <option value="admin">admin (allowed)</option>
              <option value="viewer">viewer (403 blocked)</option>
            </select>
          </label>
        </div>

        <label className="block space-y-1 text-sm">
          <span className="text-zinc-300">Audit reason</span>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100 focus:border-emerald-400 focus:outline-none"
          />
        </label>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {receipt && (
          <div className="flex items-start gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
            <span>{receipt}</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-2">
          <form method="dialog">
            <button
              type="submit"
              value="cancel"
              autoFocus
              className="rounded-lg border border-zinc-700 bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-100 hover:bg-zinc-700"
            >
              Cancel
            </button>
          </form>
          <button
            type="button"
            disabled={busy || !amount || Boolean(receipt)}
            onClick={handleApproveAndExecute}
            className="rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Verifying token..." : "Mint Token & Execute Refund"}
          </button>
        </div>
      </div>
    </dialog>
  );
}
