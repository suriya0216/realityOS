import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

function TrendChart({ title, data, dataKeys }) {
  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <h3 className="mb-3 text-sm uppercase tracking-[0.2em] text-muted">{title}</h3>
      <div className="h-[220px]">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 14, left: -12, bottom: 4 }}>
            <XAxis dataKey="x" stroke="#9aa5ce" fontSize={11} tickLine={false} axisLine={false} />
            <YAxis stroke="#9aa5ce" fontSize={11} tickLine={false} axisLine={false} />
            <Tooltip
              contentStyle={{
                background: "#0f1530",
                border: "1px solid rgba(255,255,255,0.15)",
                borderRadius: "10px",
                color: "#eef2ff",
              }}
            />
            {dataKeys.map((item) => (
              <Line key={item.key} type="monotone" dataKey={item.key} name={item.label} stroke={item.stroke} dot={false} strokeWidth={2.2} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export default TrendChart;

