function StatCard({ icon: Icon, label, value, valueClass = "text-white" }) {
  return (
    <article className="rounded-2xl border border-white/10 bg-panel/80 p-4 shadow-glass backdrop-blur">
      <div className="mb-3 flex items-center gap-2 text-sm text-muted">
        <Icon size={15} />
        {label}
      </div>
      <div className={`font-display text-3xl font-bold ${valueClass}`}>{value}</div>
    </article>
  );
}

export default StatCard;

