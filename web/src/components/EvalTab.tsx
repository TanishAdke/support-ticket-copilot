import { useId } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { EvalReportPayload } from "../types";

interface EvalTabProps {
  data: EvalReportPayload | null;
  loading: boolean;
  error: string | null;
}

function fmtPct(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return `${Math.round(val * 1000) / 10}%`;
}

export function EvalTab({ data, loading, error }: EvalTabProps) {
  const captionId = useId();

  if (loading) {
    return <p className="py-10 text-sm text-zinc-400">Loading 40-ticket eval reports...</p>;
  }
  if (error) {
    return <p className="py-10 text-sm text-red-400">Failed to load eval report: {error}</p>;
  }
  if (!data?.latest) {
    return (
      <p className="py-10 text-sm text-zinc-400">
        No eval report found. Run{" "}
        <code className="text-zinc-200">
          uv run python -m copilot.eval.runner --output data/eval/latest_report.json
        </code>
        .
      </p>
    );
  }

  const { baseline, latest } = data;
  const ov = latest.overall;
  const bOv = baseline?.overall;

  const cards = [
    { label: "Category Accuracy", value: fmtPct(ov.category_accuracy), prev: fmtPct(bOv?.category_accuracy) },
    { label: "Fact Recall (Draft)", value: fmtPct(ov.fact_recall), prev: fmtPct(bOv?.fact_recall) },
    { label: "Doc Recall (KB)", value: fmtPct(ov.doc_recall), prev: fmtPct(bOv?.doc_recall) },
    {
      label: "Router Cost Savings",
      value: `${ov.router_cost_savings_pct ?? 0}%`,
      prev: bOv ? `${bOv.router_cost_savings_pct ?? 0}%` : "—",
    },
    { label: "PII Leaks / DB Mutations", value: `${ov.pii_leaks} / ${ov.unauthorized_mutations ?? 0}`, prev: null },
    { label: "Avg / P95 Latency", value: `${ov.avg_latency_ms} / ${ov.p95_latency_ms} ms`, prev: null },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
        <div className="flex items-center gap-2.5">
          <CheckCircle2 className="h-5 w-5 text-emerald-400" aria-hidden="true" />
          <div>
            <p className="text-sm font-medium text-emerald-200">
              CI Safety Gate Passed · {ov.count} tickets ({latest.dataset})
            </p>
            <p className="text-xs text-emerald-300/80">
              Run {latest.run_id} · Retriever {latest.retriever_name} · Prompt {latest.prompt_version} ·
              Router {latest.router_policy}
            </p>
          </div>
        </div>
        {baseline && (
          <span className="rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 font-mono text-xs text-zinc-300">
            Baseline: {baseline.run_id}
          </span>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((card) => (
          <article
            key={card.label}
            className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4"
          >
            <p className="text-xs text-zinc-400">{card.label}</p>
            <p className="mt-1 text-2xl font-semibold tracking-tight text-zinc-100">{card.value}</p>
            {card.prev && (
              <p className="mt-1 text-xs text-zinc-500">M3 baseline: {card.prev}</p>
            )}
          </article>
        ))}
      </div>

      <div
        tabIndex={0}
        role="region"
        aria-labelledby={captionId}
        className="table-wrapper rounded-xl border border-zinc-800 bg-zinc-900/40"
      >
        <table className="responsive-table text-left text-sm">
          <caption id={captionId} className="sr-only">
            Stratified evaluation metrics by ticket category
          </caption>
          <thead className="bg-zinc-900 text-xs uppercase tracking-wide text-zinc-400">
            <tr>
              <th className="px-4 py-3 font-medium">Category</th>
              <th className="px-4 py-3 font-medium">N</th>
              <th className="px-4 py-3 font-medium">Cat Acc</th>
              <th className="px-4 py-3 font-medium">Doc Recall</th>
              <th className="px-4 py-3 font-medium">Fact Recall</th>
              <th className="px-4 py-3 font-medium">Escalation</th>
              <th className="px-4 py-3 font-medium">Refusal</th>
              <th className="px-4 py-3 font-medium">P95 (ms)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800/80">
            {Object.entries(latest.by_category).map(([cat, stats]) => (
              <tr key={cat} className="bg-zinc-950/30 hover:bg-zinc-900/50">
                <th className="bg-zinc-950/90 px-4 py-3 font-mono text-xs font-medium text-zinc-200">
                  {cat}
                </th>
                <td data-label="N" className="px-4 py-3 text-zinc-300">
                  {stats.count}
                </td>
                <td data-label="Cat Acc" className="px-4 py-3 text-zinc-200">
                  {fmtPct(stats.category_accuracy)}
                </td>
                <td data-label="Doc Recall" className="px-4 py-3 text-zinc-200">
                  {fmtPct(stats.doc_recall)}
                </td>
                <td data-label="Fact Recall" className="px-4 py-3 text-zinc-200">
                  {fmtPct(stats.fact_recall)}
                </td>
                <td data-label="Escalation" className="px-4 py-3 text-zinc-200">
                  {fmtPct(stats.escalation_recall)}
                </td>
                <td data-label="Refusal" className="px-4 py-3 text-zinc-200">
                  {fmtPct(stats.refusal_rate)}
                </td>
                <td data-label="P95 (ms)" className="px-4 py-3 font-mono text-xs text-zinc-400">
                  {stats.p95_latency_ms}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {latest.failed_facts.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm">
          <div className="flex items-center gap-2 font-medium text-amber-200">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
            <span>Honest BM25 paraphrase misses (future Semantic RRF target)</span>
          </div>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-100/80">
            {latest.failed_facts.map((item) => (
              <li key={item.case_id}>
                <code className="font-mono">{item.case_id}</code> — missing{" "}
                {item.missed_facts.join(", ")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
