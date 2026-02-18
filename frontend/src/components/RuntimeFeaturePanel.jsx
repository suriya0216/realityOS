function toneForSystemType(systemType) {
  if (!systemType) {
    return "text-muted bg-white/10";
  }
  if (systemType.includes("CRITICAL")) {
    return "text-danger bg-danger/20";
  }
  if (systemType.includes("CONGESTION") || systemType.includes("DECLINE")) {
    return "text-warning bg-warning/20";
  }
  if (systemType.includes("GROWTH")) {
    return "text-accent bg-accent/20";
  }
  return "text-accent bg-accent/20";
}

function RuntimeFeaturePanel({ runtimeFeature }) {
  const tone = toneForSystemType(runtimeFeature?.system_type || "");
  const risk5m = typeof runtimeFeature?.predicted_risk_5m === "number" ? Math.round(runtimeFeature.predicted_risk_5m * 100) : null;
  const confidence = typeof runtimeFeature?.confidence === "number" ? Math.round(runtimeFeature.confidence * 100) : null;

  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm uppercase tracking-[0.2em] text-muted">Runtime Feature Prediction</h3>
        <span className={`rounded-full px-3 py-1 text-xs font-mono ${tone}`}>
          {runtimeFeature?.system_type || "PENDING"}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2 text-xs font-mono">
        <div className="rounded-lg border border-white/10 bg-canvas/60 p-2">
          <p className="text-muted">Trend</p>
          <p className="mt-1 text-white">{runtimeFeature?.trend_direction || "--"}</p>
        </div>
        <div className="rounded-lg border border-white/10 bg-canvas/60 p-2">
          <p className="text-muted">People 5m</p>
          <p className="mt-1 text-white">{runtimeFeature?.predicted_people_5m ?? "--"}</p>
        </div>
        <div className="rounded-lg border border-white/10 bg-canvas/60 p-2">
          <p className="text-muted">Risk 5m</p>
          <p className="mt-1 text-white">{risk5m !== null ? `${risk5m}%` : "--"}</p>
        </div>
      </div>

      <p className="mt-3 text-xs leading-relaxed text-white/80">
        {runtimeFeature?.rationale || "Runtime system-type prediction will appear after telemetry warm-up."}
      </p>

      <p className="mt-2 text-[11px] text-muted">
        Confidence: <span className="text-white">{confidence !== null ? `${confidence}%` : "--"}</span>
      </p>
    </section>
  );
}

export default RuntimeFeaturePanel;
