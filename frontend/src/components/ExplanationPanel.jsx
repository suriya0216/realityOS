function ExplanationPanel({ explanation }) {
  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <h3 className="mb-3 text-sm uppercase tracking-[0.2em] text-muted">Explainability</h3>
      <p className="text-sm leading-relaxed text-white/85">{explanation || "The explainability engine will provide causal reasoning once telemetry is active."}</p>
    </section>
  );
}

export default ExplanationPanel;

