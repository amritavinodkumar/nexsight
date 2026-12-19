import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, AreaChart, Area, LineChart, Line,
  PieChart, Pie, Cell, Legend } from "recharts";
import clsx from "clsx";
import { catColor } from "../lib/format";
import { useApp } from "../lib/app";

const axis = { stroke: "rgb(var(--faint))", fontSize: 11, tickLine: false, axisLine: false } as const;

function TipBox({ active, payload, label }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-surface/95 backdrop-blur px-3 py-2 shadow-pop text-xs">
      {label && <div className="mb-1 font-semibold text-ink">{label}</div>}
      {payload.map((p) => (
        <div key={p.name} className="flex items-center gap-2 text-muted">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
          <span>{p.name}</span><span className="ml-auto pl-3 font-semibold text-ink tabular">{p.value ?? "—"}</span>
        </div>
      ))}
      <div className="mt-1 text-2xs text-faint">Click to see underlying records</div>
    </div>
  );
}

export function CategoryBars({ data, onPick, height = 260 }: { data: { category: string; label: string; value: number }[]; onPick?: (c: string, label: string) => void; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }} barCategoryGap={6}>
        <XAxis type="number" {...axis} allowDecimals={false} />
        <YAxis type="category" dataKey="label" width={150} {...axis} tick={{ fill: "rgb(var(--muted))", fontSize: 12 }} />
        <Tooltip content={<TipBox />} cursor={{ fill: "rgb(var(--raised))" }} />
        <Bar dataKey="value" name="Messages" radius={[0, 6, 6, 0]} onClick={(_: unknown, i: number) => onPick?.(data[i].category, data[i].label)} className="cursor-pointer">
          {data.map((d) => <Cell key={d.category} fill={catColor(d.category)} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ActivityArea({ data, onPick, height = 240, keys = ["messages", "concerns"], labels }: { data: Record<string, number | string>[]; onPick?: (week: string) => void; height?: number; keys?: string[]; labels?: Record<string, string> }) {
  const colors: Record<string, string> = { messages: "rgb(var(--azure))", concerns: "rgb(var(--lav))", questions: "rgb(var(--cyan))", mine: "rgb(var(--mint))" };
  const names: Record<string, string> = { messages: "All messages", concerns: "Student concerns", questions: "Student queries", ...labels };
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ left: -18, right: 8, top: 8 }} onClick={(e) => e?.activeLabel && onPick?.(String(e.activeLabel))}>
        <defs>{keys.map((k) => (
          <linearGradient key={k} id={`g-${k}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={colors[k]} stopOpacity={0.35} /><stop offset="100%" stopColor={colors[k]} stopOpacity={0} />
          </linearGradient>))}
        </defs>
        <CartesianGrid stroke="rgb(var(--line))" strokeDasharray="2 6" vertical={false} />
        <XAxis dataKey="week" {...axis} /><YAxis {...axis} allowDecimals={false} />
        <Tooltip content={<TipBox />} />
        {keys.map((k) => <Area key={k} type="monotone" dataKey={k} name={names[k] ?? k} stroke={colors[k]} strokeWidth={2} fill={`url(#g-${k})`} className="cursor-pointer" activeDot={{ r: 4 }} />)}
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function IssueFlow({ data, height = 220, onPick }: { data: { week: string; opened: number; resolved: number; open_at_end: number }[]; height?: number; onPick?: (status?: string) => void }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: -18, right: 8, top: 8 }} barGap={2}>
        <CartesianGrid stroke="rgb(var(--line))" strokeDasharray="2 6" vertical={false} />
        <XAxis dataKey="week" {...axis} /><YAxis {...axis} allowDecimals={false} />
        <Tooltip content={<TipBox />} cursor={{ fill: "rgb(var(--raised))" }} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 11, color: "rgb(var(--muted))" }} />
        <Bar dataKey="opened" name="Opened" fill="rgb(var(--amber))" radius={[4, 4, 0, 0]} onClick={() => onPick?.()} className="cursor-pointer" />
        <Bar dataKey="resolved" name="Resolved" fill="rgb(var(--mint))" radius={[4, 4, 0, 0]} onClick={() => onPick?.("resolved")} className="cursor-pointer" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ResponseTrend({ data, height = 200 }: { data: { week: string; asked: number; responded: number; median_response_h: number | null }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ left: -18, right: 8, top: 8 }}>
        <CartesianGrid stroke="rgb(var(--line))" strokeDasharray="2 6" vertical={false} />
        <XAxis dataKey="week" {...axis} /><YAxis {...axis} allowDecimals={false} />
        <Tooltip content={<TipBox />} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 11 }} />
        <Line type="monotone" dataKey="asked" name="Queries asked" stroke="rgb(var(--azure))" strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="responded" name="Got a staff response" stroke="rgb(var(--mint))" strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="median_response_h" name="Median response (h)" stroke="rgb(var(--lav))" strokeDasharray="4 4" strokeWidth={1.6} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

const DONUT = ["rgb(var(--lav))", "rgb(var(--cyan))", "rgb(var(--azure))", "rgb(var(--amber))", "rgb(var(--mint))", "rgb(var(--rose))", "rgb(var(--faint))"];
export function Donut({ data, height = 180, centerLabel, onPick }: { data: { name: string; value: number }[]; height?: number; centerLabel?: string; onPick?: (name: string) => void }) {
  const total = data.reduce((a, b) => a + b.value, 0);
  return (
    <div className="relative" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="92%" paddingAngle={2} stroke="none"
            onClick={(d: { name: string }) => onPick?.(d.name)} className="cursor-pointer">
            {data.map((_, i) => <Cell key={i} fill={DONUT[i % DONUT.length]} />)}
          </Pie>
          <Tooltip content={<TipBox />} />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
        <div><div className="font-display text-2xl font-bold tabular">{total}</div>{centerLabel && <div className="text-2xs text-faint">{centerLabel}</div>}</div>
      </div>
    </div>
  );
}
export const donutColor = (i: number) => DONUT[i % DONUT.length];

/** Department × category heat matrix. Each cell drills into the underlying messages. */
export function HeatMatrix({ rows, categories, labels }: { rows: Record<string, number | string>[]; categories: string[]; labels: Record<string, string> }) {
  const { setDrill, days } = useApp();
  const max = Math.max(1, ...rows.flatMap((r) => categories.map((c) => Number(r[c] ?? 0))));
  const used = categories.filter((c) => rows.some((r) => Number(r[c] ?? 0) > 0));
  if (!rows.length) return <div className="text-sm text-muted py-6 text-center">No concern activity in this period.</div>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate" style={{ borderSpacing: 4 }}>
        <thead>
          <tr>
            <th />
            {used.map((c) => (
              <th key={c} className="text-2xs font-medium text-faint align-bottom pb-1 px-1">
                <div className="flex flex-col items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(c) }} />
                  <span className="whitespace-nowrap">{labels[c]?.replace(/ (question|concern|problem|issue|doubt)$/i, "")}</span></div>
              </th>))}
            <th className="text-2xs font-medium text-faint pb-1">Total</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={String(r.department)}>
              <td className="pr-2 text-sm font-semibold text-ink whitespace-nowrap">{r.department}</td>
              {used.map((c) => {
                const v = Number(r[c] ?? 0);
                const a = v / max;
                return (
                  <td key={c} className="p-0">
                    <button disabled={!v} onClick={() => setDrill({ title: `${r.department} · ${labels[c]}`, kind: "concerns", params: { department: String(r.department), category: c, days } })}
                      className={clsx("h-10 w-full min-w-[52px] rounded-md text-xs font-semibold tabular transition-transform hover:scale-[1.04] focus-visible:scale-[1.04]",
                        v ? "text-ink" : "text-faint/60 cursor-default")}
                      style={{ background: v ? `color-mix(in srgb, ${catColor(c)} ${Math.round(14 + a * 62)}%, transparent)` : "rgb(var(--raised))" }}
                      aria-label={`${r.department} ${labels[c]}: ${v}`}>
                      {v || "·"}
                    </button>
                  </td>);
              })}
              <td className="pl-2 text-sm font-bold tabular text-ink text-center">{r.total}</td>
            </tr>))}
        </tbody>
      </table>
    </div>
  );
}
