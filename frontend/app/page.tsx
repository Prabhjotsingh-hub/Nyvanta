import { HealthPanel } from "@/components/HealthPanel";

const FOUNDATION_MODULES = [
  {
    title: "FastAPI Modular Monolith",
    description:
      "Typed REST foundation under /api/v1 with Pydantic v2 validation, structured JSON logging, and standardized error envelopes.",
  },
  {
    title: "PostgreSQL 16 + pgvector",
    description:
      "Single source of truth for relational, full-text, vector, and future LangGraph checkpoint persistence.",
  },
  {
    title: "Redis 7 & Celery Worker",
    description:
      "Asynchronous job infrastructure with JSON serialization, timeouts, retry defaults, and smoke-test verification.",
  },
];

export default function HomePage() {
  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-widest text-gold-600">
          AI-Powered Legal Intelligence Platform
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-brand-900">
          NYVANTA Engineering Foundation
        </h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-slate-600">
          This Phase 1 dashboard verifies connectivity between the Next.js frontend shell,
          the FastAPI backend API, PostgreSQL 16 (with pgvector), and Redis 7. Authentication,
          document ingestion, hybrid RAG, and courtroom simulations will be delivered in Phases 2–7.
        </p>
      </section>

      <HealthPanel />

      <section className="grid gap-4 md:grid-cols-3">
        {FOUNDATION_MODULES.map((mod) => (
          <article
            key={mod.title}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="text-sm font-semibold text-brand-900">{mod.title}</h3>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">{mod.description}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
