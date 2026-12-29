import { ShieldCheck, GitBranch, Cpu, BarChart3 } from "lucide-react";

const MILESTONES = [
  { id: "M0", label: "Foundation, schemas, SQLite WAL, CI", status: "Done", icon: GitBranch },
  { id: "M1", label: "RU/EN KB corpus & PII redaction gate", status: "Next", icon: ShieldCheck },
  { id: "M2", label: "MCP server & signed approval tokens", status: "Planned", icon: ShieldCheck },
  { id: "M3", label: "Fast vs. reasoning router & traces", status: "Planned", icon: Cpu },
  { id: "M4", label: "40-ticket stratified eval suite", status: "Planned", icon: BarChart3 },
];

export default function App() {
  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100 px-6 py-12">
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="space-y-3 border-b border-zinc-800 pb-6">
          <p className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            M0 Foundation · Draft-Only Copilot Mode
          </p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Support-Ticket AI Copilot
          </h1>
          <p className="max-w-2xl text-sm text-zinc-400 sm:text-base">
            RU/EN operator copilot combining MCP tool sandboxing, single-use server approval
            tokens, pre-prompt PII redaction, model routing, and stratified 40-ticket evaluations.
          </p>
        </header>

        <section aria-label="Build Milestones" className="grid gap-3 sm:grid-cols-2">
          {MILESTONES.map(({ id, label, status, icon: Icon }) => (
            <article
              key={id}
              className="flex items-start justify-between rounded-xl border border-zinc-800 bg-zinc-900/60 p-4"
            >
              <div className="flex items-start gap-3">
                <Icon className="mt-0.5 h-5 w-5 text-zinc-400" aria-hidden="true" />
                <div>
                  <h2 className="text-sm font-medium text-zinc-100">{id}</h2>
                  <p className="text-sm text-zinc-400">{label}</p>
                </div>
              </div>
              <span
                className={
                  status === "Done"
                    ? "rounded-md bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-300"
                    : "rounded-md bg-zinc-800 px-2 py-0.5 text-xs font-medium text-zinc-300"
                }
              >
                {status}
              </span>
            </article>
          ))}
        </section>
      </div>
    </main>
  );
}
