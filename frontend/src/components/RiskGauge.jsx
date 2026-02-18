function RiskGauge({ value }) {
  const clamped = Math.max(0, Math.min(1, value));
  const angle = Math.round(clamped * 180);
  const color = clamped > 0.65 ? "#ff5c7a" : clamped > 0.4 ? "#f9a826" : "#34d6b3";

  return (
    <div className="flex flex-col items-center">
      <div
        className="relative h-36 w-72 overflow-hidden rounded-t-full border border-white/15 bg-panel2"
        style={{
          background: `conic-gradient(from 180deg at 50% 100%, ${color} ${angle}deg, rgba(255,255,255,0.12) ${angle}deg 180deg)`,
        }}
      >
        <div className="absolute bottom-0 left-1/2 h-2/3 w-2/3 -translate-x-1/2 rounded-t-full bg-panel" />
        <div
          className="absolute bottom-0 left-1/2 h-[2px] origin-left bg-white"
          style={{ width: "38%", transform: `rotate(${angle - 180}deg)` }}
        />
      </div>
      <div className="-mt-2 font-display text-4xl font-bold" style={{ color }}>
        {Math.round(clamped * 100)}%
      </div>
    </div>
  );
}

export default RiskGauge;

