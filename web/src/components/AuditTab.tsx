import { useId } from "react";
import type { AuditEvent } from "../types";

interface AuditTabProps {
  events: AuditEvent[];
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}

export function AuditTab({ events, loading, error, onRefresh }: AuditTabProps) {
  const captionId = useId();

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-zinc-400">
          Every triage decision, PII mask count, approval token issuance, and denied action is
          recorded without raw secrets.
        </p>
        <button
          type="button"
          onClick={onRefresh}
          className="shrink-0 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
        >
          Refresh
        </button>
      </div>

      {loading && <p className="text-sm text-zinc-400">Loading audit events...</p>}
      {error && <p className="text-sm text-red-400">{error}</p>}

      {!loading && !error && (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
          className="table-wrapper rounded-xl border border-zinc-800 bg-zinc-900/40"
        >
          <table className="responsive-table text-left text-sm">
            <caption id={captionId} className="sr-only">
              Recent security and triage audit log events
            </caption>
            <thead className="bg-zinc-900 text-xs uppercase tracking-wide text-zinc-400">
              <tr>
                <th className="px-4 py-3 font-medium">Event</th>
                <th className="px-4 py-3 font-medium">Actor</th>
                <th className="px-4 py-3 font-medium">Ticket</th>
                <th className="px-4 py-3 font-medium">Payload</th>
                <th className="px-4 py-3 font-medium">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/80">
              {events.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-zinc-500">
                    No audit events yet — triage a ticket to populate the log.
                  </td>
                </tr>
              ) : (
                events.map((ev) => (
                  <tr key={ev.id} className="bg-zinc-950/30 align-top">
                    <th className="bg-zinc-950/90 px-4 py-3 font-mono text-xs text-emerald-300">
                      {ev.event_type}
                    </th>
                    <td data-label="Actor" className="px-4 py-3 text-xs text-zinc-300">
                      {ev.actor}
                    </td>
                    <td data-label="Ticket" className="px-4 py-3 font-mono text-xs text-zinc-300">
                      {ev.ticket_id ?? "—"}
                    </td>
                    <td
                      data-label="Payload"
                      className="max-w-md truncate px-4 py-3 font-mono text-xs text-zinc-400"
                      title={ev.payload_json}
                    >
                      {ev.payload_json}
                    </td>
                    <td data-label="Timestamp" className="px-4 py-3 font-mono text-xs text-zinc-500">
                      {ev.created_at.slice(0, 19).replace("T", " ")}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
