function DecisionPanel({ decision, confidence, alert }) {
  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm uppercase tracking-[0.2em] text-muted">AI Decision</h3>
        <span className={`rounded-full px-3 py-1 text-xs font-mono ${alert ? "bg-danger/20 text-danger" : "bg-accent/20 text-accent"}`}>
          {alert ? "ALERT" : "NORMAL"}
        </span>
      </div>

      <p className="min-h-[68px] text-sm leading-relaxed text-white/90">{decision || "Waiting for first decision payload..."}</p>

      <div className="mt-4 text-xs font-mono text-muted">
        Confidence: <span className="text-white">{typeof confidence === "number" ? `${Math.round(confidence * 100)}%` : "--"}</span>
      </div>
    </section>
  );
}

export default DecisionPanel;

