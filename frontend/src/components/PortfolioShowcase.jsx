import { BrainCircuit, Camera, Cpu, GitBranch, LogOut, ShieldCheck, Sparkles, Waves } from "lucide-react";

function PortfolioShowcase({ session, status, snapshot, onProjectLogout }) {
  const modules = [
    {
      icon: Camera,
      title: "Perception Engine",
      detail: `${snapshot?.perception?.people_count ?? "--"} people | ${snapshot?.perception?.density_level ?? "--"} density`,
      sub: `Motion ${(Math.round((snapshot?.perception?.motion_intensity ?? 0) * 100) || 0).toString()}%`,
      accent: "text-accent",
    },
    {
      icon: BrainCircuit,
      title: "Behavior Intelligence",
      detail: `Engagement ${Math.round((snapshot?.behavior?.engagement_score ?? 0) * 100)}%`,
      sub: `Risk Index ${Math.round((snapshot?.behavior?.risk_index ?? 0) * 100)}%`,
      accent: "text-warning",
    },
    {
      icon: GitBranch,
      title: "Prediction Engine",
      detail: `+2m Crowd ${snapshot?.prediction?.predicted_people ?? "--"}`,
      sub: `Risk ${(Math.round((snapshot?.prediction?.risk_probability ?? 0) * 100) || 0).toString()}%`,
      accent: "text-danger",
    },
    {
      icon: Cpu,
      title: "Runtime Feature",
      detail: snapshot?.runtime_feature?.system_type || "PENDING",
      sub: `Trend ${snapshot?.runtime_feature?.trend_direction || "--"}`,
      accent: "text-accent",
    },
    {
      icon: Sparkles,
      title: "Decision Engine",
      detail: snapshot?.decision?.decision || "Waiting for decision output",
      sub: `Confidence ${Math.round((snapshot?.decision?.confidence ?? 0) * 100)}%`,
      accent: "text-warning",
    },
    {
      icon: Waves,
      title: "Explainability",
      detail: snapshot?.explanation || "Telemetry reasoning will appear here",
      sub: "Human-readable causal narrative",
      accent: "text-muted",
    },
  ];

  return (
    <section className="grid gap-4">
      <article className="relative overflow-hidden rounded-3xl border border-white/10 bg-panel p-6 shadow-glass sm:p-8">
        <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-accent/15 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-28 -left-28 h-72 w-72 rounded-full bg-warning/10 blur-3xl" />

        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.3em] text-muted">Project Portfolio</p>
            <h1 className="mt-2 font-display text-3xl font-bold tracking-tight sm:text-5xl">RealityOS Autonomous Decision Platform</h1>
            <p className="mt-3 max-w-3xl text-sm leading-relaxed text-white/80 sm:text-base">
              A full-stack AI operating system that perceives live environments, predicts behavioral shifts, generates decisions,
              and explains every recommendation in real time.
            </p>

            <div className="mt-5 flex flex-wrap gap-2">
              <span className="rounded-full border border-white/15 bg-canvas/60 px-3 py-1 text-[11px] font-mono uppercase tracking-[0.15em] text-white/90">
                Stream {status.toUpperCase()}
              </span>
              <span className="rounded-full border border-white/15 bg-canvas/60 px-3 py-1 text-[11px] font-mono uppercase tracking-[0.15em] text-white/90">
                Operator {session.name}
              </span>
              <span className="rounded-full border border-white/15 bg-canvas/60 px-3 py-1 text-[11px] font-mono uppercase tracking-[0.15em] text-white/90">
                Voice Enabled
              </span>
            </div>
          </div>

          <div className="grid w-full gap-2 sm:w-auto">
            <button
              type="button"
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/15 bg-canvas/70 px-4 py-2 text-xs font-semibold text-white transition hover:border-accent/60 hover:text-accent"
            >
              <ShieldCheck size={14} />
              Demo Ready
            </button>
            <button
              type="button"
              onClick={onProjectLogout}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/15 bg-canvas/70 px-4 py-2 text-xs font-semibold text-white transition hover:border-danger/60 hover:text-danger"
            >
              <LogOut size={14} />
              Project Logout
            </button>
          </div>
        </div>
      </article>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {modules.map((item) => {
          const Icon = item.icon;
          return (
            <article key={item.title} className="rounded-2xl border border-white/10 bg-panel2/95 p-4 shadow-glass">
              <div className="mb-2 flex items-center gap-2">
                <Icon size={15} className={item.accent} />
                <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">{item.title}</p>
              </div>
              <p className="line-clamp-2 min-h-[38px] text-sm text-white/90">{item.detail}</p>
              <p className="mt-2 text-[11px] text-muted">{item.sub}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}

export default PortfolioShowcase;
