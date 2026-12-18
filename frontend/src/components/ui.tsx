import { useEffect, useRef, type ReactNode } from "react";
import clsx from "clsx";
import { X, ArrowUpRight, ArrowDownRight, Minus, Sparkles, Lock, FlaskConical, ShieldCheck, Radar, Info } from "lucide-react";
import { initials, titleCase } from "../lib/format";

// ------------------------------------------------------------------ layout primitives
export function Panel({ title, eyebrow, action, children, className, pad = true, id }: {
  title?: ReactNode; eyebrow?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; pad?: boolean; id?: string;
}) {
  return (
    <section id={id} className={clsx("panel animate-rise min-w-0", className)}>
      {(title || eyebrow || action) && (
        <header className="flex items-start justify-between gap-3 px-5 pt-5">
          <div className="min-w-0">
            {eyebrow && <div className="eyebrow mb-0.5">{eyebrow}</div>}
            {title && <h3 className="text-[17px] font-semibold text-ink leading-snug">{title}</h3>}
          </div>
          {action && <div className="shrink-0 flex items-center gap-1">{action}</div>}
        </header>
      )}
      <div className={clsx(pad && "p-5", (title || eyebrow) && pad && "pt-3")}>{children}</div>
    </section>
  );
}

export function PageHeader({ eyebrow, title, subtitle, actions }: { eyebrow?: ReactNode; title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 mb-7 animate-rise">
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow mb-2">{eyebrow}</div>}
        <h1 className="text-[32px] md:text-[42px] leading-[1.08] font-medium tracking-[-0.025em] text-ink">{title}</h1>
        {subtitle && <p className="mt-2 text-sm text-muted max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

// ------------------------------------------------------------------ badges
/** Solid colour pills, as in the reference design; --on-accent keeps text legible in both themes. */
const TONES = {
  neutral: "bg-raised text-muted",
  lav: "bg-lav text-on-accent",
  cyan: "bg-cyan text-on-accent",
  azure: "bg-azure text-on-accent",
  amber: "bg-amber text-on-accent",
  rose: "bg-rose text-on-accent",
  mint: "bg-mint text-on-accent",
} as const;
export type Tone = keyof typeof TONES;

export function Badge({ tone = "neutral", children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return <span className={clsx("chip whitespace-nowrap", TONES[tone], className)}>{icon}{children}</span>;
}

const STATUS_TONE: Record<string, Tone> = {
  pending: "amber", follow_up: "lav", answered: "azure", resolved: "mint",
  new: "lav", awaiting_verification: "amber", verified: "cyan", assigned: "azure", in_progress: "azure", closed: "neutral",
  detected: "lav", under_review: "amber", dismissed: "neutral", promoted: "cyan",
  flagged: "rose", confirmed: "rose", false_positive: "neutral", referred: "azure",
  unanswered: "amber", partially_answered: "lav", needs_clarification: "cyan",
};
const STATUS_LABEL: Record<string, string> = { new: "Newly identified", detected: "Detected pattern", follow_up: "Follow-up",
  needs_clarification: "Needs clarification", partially_answered: "Partially answered", false_positive: "False positive" };
export const statusLabel = (s: string) => STATUS_LABEL[s] ?? titleCase(s);
export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={STATUS_TONE[status] ?? "neutral"}>{status === "verified" && <ShieldCheck size={11} />}{status === "detected" && <Radar size={11} />}{statusLabel(status)}</Badge>;
}

export function PriorityBadge({ priority }: { priority: string }) {
  const tone: Tone = priority === "critical" ? "rose" : priority === "high" ? "amber" : priority === "medium" ? "azure" : "neutral";
  return <Badge tone={tone}><span className={clsx("h-1.5 w-1.5 rounded-full", priority === "low" ? "bg-faint" : "bg-current opacity-70")} />{titleCase(priority)}</Badge>;
}

export function ImpactBadge({ impact }: { impact: string }) {
  return <Badge tone={impact === "high" ? "rose" : impact === "medium" ? "amber" : "neutral"}>{titleCase(impact)} impact</Badge>;
}

export function Trend({ trend, value }: { trend?: string; value?: number | null }) {
  if (trend === undefined && value === null)
    return <span className="text-2xs text-faint" title="Too few records in the previous period for a meaningful percentage">low base</span>;
  const t = trend ?? (value == null ? "steady" : value > 5 ? "rising" : value < -5 ? "falling" : "steady");
  const Icon = t === "rising" || t === "new" ? ArrowUpRight : t === "falling" ? ArrowDownRight : Minus;
  const color = t === "rising" ? "text-rose" : t === "new" ? "text-lav" : t === "falling" ? "text-mint" : "text-faint";
  return (
    <span className={clsx("inline-flex items-center gap-0.5 text-xs font-semibold tabular", color)}>
      <Icon size={13} strokeWidth={2.5} />
      {value != null ? `${value > 0 ? "+" : ""}${value}%` : titleCase(t)}
    </span>
  );
}

export function DemoBadge({ className }: { className?: string }) {
  return <Badge tone="amber" className={className} icon={<FlaskConical size={11} />}>Simulated</Badge>;
}

export function AiBadge({ children = "AI-detected" }: { children?: ReactNode }) {
  return <Badge tone="lav" icon={<Sparkles size={11} />}>{children}</Badge>;
}

// ------------------------------------------------------------------ data primitives
export function Confidence({ value, compact }: { value: number; compact?: boolean }) {
  const pct = Math.round(value * 100);
  const color = value >= 0.8 ? "rgb(var(--lav))" : value >= 0.65 ? "rgb(var(--azure))" : "rgb(var(--amber))";
  const r = compact ? 6 : 8, c = 2 * Math.PI * r, sz = (r + 2.5) * 2;
  return (
    <span className="inline-flex items-center gap-1.5" title={`Model confidence ${pct}% — indicates pattern strength, not certainty of fact`}>
      <svg width={sz} height={sz} className="-rotate-90" aria-hidden>
        <circle cx={sz / 2} cy={sz / 2} r={r} fill="none" stroke="rgb(var(--line-strong))" strokeWidth={2.5} />
        <circle cx={sz / 2} cy={sz / 2} r={r} fill="none" stroke={color} strokeWidth={2.5} strokeLinecap="round"
          strokeDasharray={`${(c * pct) / 100} ${c}`} />
      </svg>
      <span className="text-xs tabular text-muted">{pct}%</span>
    </span>
  );
}

/** Progress ring with a centred percentage (used beside people and categories). */
export function Ring({ value, size = 40, color = "rgb(var(--amber))", label }: { value: number; size?: number; color?: string; label?: ReactNode }) {
  const pct = Math.max(0, Math.min(100, Math.round(value)));
  const stroke = Math.max(3, size / 11), r = size / 2 - stroke / 2, c = 2 * Math.PI * r;
  return (
    <span className="relative inline-grid place-items-center shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgb(var(--line-strong) / 0.6)" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeDasharray={`${(c * pct) / 100} ${c}`} />
      </svg>
      <span className="relative text-[10px] font-semibold tabular">{label ?? `${pct}%`}</span>
    </span>
  );
}

/** Multi-colour segmented bar with a dot legend. */
export function SegmentBar({ parts, height = 10 }: { parts: { label: string; value: number; color: string }[]; height?: number }) {
  const total = parts.reduce((a, p) => a + p.value, 0) || 1;
  return (
    <div>
      <div className="flex w-full gap-1" style={{ height }}>
        {parts.filter((p) => p.value > 0).map((p) => (
          <div key={p.label} className="rounded-full" title={`${p.label}: ${p.value}`} style={{ width: `${(p.value / total) * 100}%`, background: p.color }} />))}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {parts.map((p) => <span key={p.label} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: p.color }} />{p.label} <span className="tabular text-ink font-medium">{p.value}</span></span>)}
      </div>
    </div>
  );
}

export function Sparkline({ data, color = "rgb(var(--lav))", width = 96, height = 26, fill = true }: {
  data: number[]; color?: string; width?: number; height?: number; fill?: boolean;
}) {
  if (!data.length) return null;
  const max = Math.max(...data, 1);
  const step = width / Math.max(data.length - 1, 1);
  const pts = data.map((v, i) => [i * step, height - 2 - (v / max) * (height - 4)]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  return (
    <svg width={width} height={height} className="overflow-visible" aria-hidden>
      {fill && <path d={`${d} L${width},${height} L0,${height} Z`} fill={color} opacity={0.12} />}
      <path d={d} fill="none" stroke={color} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r={2.2} fill={color} />
    </svg>
  );
}

export function Meter({ value, max, color = "bg-lav", className }: { value: number; max: number; color?: string; className?: string }) {
  return (
    <div className={clsx("h-1.5 w-full rounded-full bg-line-strong/40 overflow-hidden", className)}>
      <div className={clsx("h-full rounded-full transition-all duration-700", color)} style={{ width: `${max ? Math.min(100, (value / max) * 100) : 0}%` }} />
    </div>
  );
}

/** Stat tile: label top-left, figure bottom-right, matching the reference's metric cards. */
export function Figure({ label, value, sub, tone, onClick, icon }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "rose" | "amber" | "lav" | "cyan" | "mint"; onClick?: () => void; icon?: ReactNode }) {
  const Comp = onClick ? "button" : "div";
  return (
    <Comp onClick={onClick} className={clsx("tile group flex min-h-[112px] min-w-0 flex-col justify-between p-4 text-left transition", onClick && "hover:bg-raised hover:border-line-strong/70")}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-[13px] font-medium text-muted first-letter:uppercase">{label}</span>
        {onClick && <ArrowUpRight size={14} className="text-faint transition group-hover:text-ink" />}
      </div>
      <div className="mt-3 flex items-end justify-between gap-2">
        {icon ? <span className={clsx("grid h-9 w-9 place-items-center rounded-full", tone ? `bg-${tone} text-on-accent` : "bg-surface text-ink")}>{icon}</span>
          : <span className="min-w-0 text-xs text-muted leading-snug">{sub}</span>}
        <span className={clsx("font-display text-[34px] leading-none font-semibold tracking-tight tabular", tone ? `text-${tone}` : "text-ink")}>{value}</span>
      </div>
      {icon && sub && <div className="mt-2 text-xs text-muted">{sub}</div>}
    </Comp>
  );
}

/** Top-of-page metric card (the large cards on the dashboard row). */
export function StatCard({ label, value, unit, icon, badge, tone = "lav", onClick, sub }: {
  label: string; value: ReactNode; unit?: ReactNode; icon: ReactNode; badge?: ReactNode; tone?: Tone; onClick?: () => void; sub?: ReactNode;
}) {
  const Comp = onClick ? "button" : "div";
  return (
    <Comp onClick={onClick} className={clsx("panel animate-rise flex min-h-[132px] md:min-h-[148px] flex-col justify-between p-4 md:p-5 text-left", onClick && "transition hover:-translate-y-0.5")}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-sm font-medium text-ink">{label}</span>
        {badge}
      </div>
      <div>
        <div className="flex items-end justify-between gap-3">
          <span className={clsx("grid h-9 w-9 md:h-11 md:w-11 place-items-center rounded-full shrink-0", TONES[tone])}>{icon}</span>
          <span className="font-display text-[32px] md:text-[44px] leading-none font-semibold tracking-[-0.03em] tabular">{value}{unit && <span className="ml-0.5 text-xl font-medium text-muted">{unit}</span>}</span>
        </div>
        {sub && <div className="mt-2.5 text-xs text-muted">{sub}</div>}
      </div>
    </Comp>
  );
}

export function Avatar({ name, size = 28, tone = "lav" }: { name: string; size?: number; tone?: Tone }) {
  return (
    <span className={clsx("inline-grid place-items-center rounded-full font-semibold shrink-0", TONES[tone])}
      style={{ width: size, height: size, fontSize: size * 0.38 }}>{initials(name)}</span>
  );
}

// ------------------------------------------------------------------ states
export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("relative overflow-hidden rounded-lg bg-raised", className)}>
    <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-line/40 to-transparent" />
  </div>;
}

export function PageSkeleton() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-8 w-72" />
      <Skeleton className="h-28 w-full" />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Skeleton className="h-72 lg:col-span-2" /><Skeleton className="h-72" />
      </div>
    </div>
  );
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-6">
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-full bg-raised text-faint">{icon ?? <Info size={18} />}</div>
      <div className="font-semibold text-ink">{title}</div>
      {children && <p className="mt-1 text-sm text-muted max-w-sm">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return <div className="panel p-5 text-sm text-rose border-rose/30">Could not load: {msg}</div>;
}

export function Restricted({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-xl border border-dashed border-line-strong bg-sunken/50 px-3 py-2 text-xs text-muted">
      <Lock size={13} className="mt-0.5 shrink-0" /><span>{children}</span>
    </div>
  );
}

// ------------------------------------------------------------------ interaction
export function Segmented<T extends string | number>({ value, onChange, options, size = "sm" }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; size?: "sm" | "xs";
}) {
  return (
    <div role="tablist" className="inline-flex rounded-full bg-sunken/80 p-1 border border-line/60">
      {options.map((o) => (
        <button key={String(o.value)} role="tab" aria-selected={o.value === value} onClick={() => onChange(o.value)}
          className={clsx("rounded-full font-medium transition-all", size === "sm" ? "px-3.5 py-1.5 text-xs" : "px-2.5 py-0.5 text-2xs",
            o.value === value ? "bg-ink text-canvas" : "text-muted hover:text-ink")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Drawer({ open, onClose, title, children, width = 520, subtitle }: {
  open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; width?: number; subtitle?: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    ref.current?.focus();
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-[2px]" onClick={onClose} />
      <aside ref={ref} tabIndex={-1} role="dialog" aria-modal aria-label={typeof title === "string" ? title : "panel"}
        className="absolute right-0 sm:right-3 top-0 sm:top-3 bottom-0 sm:bottom-3 max-w-full sm:max-w-[calc(100%-24px)] bg-surface border border-line sm:rounded-[26px] shadow-pop flex flex-col animate-slideIn outline-none overflow-hidden"
        style={{ width }}>
        <header className="flex items-start justify-between gap-3 px-5 py-4 border-b border-line">
          <div className="min-w-0"><div className="font-display text-[17px] font-semibold text-ink">{title}</div>
            {subtitle && <div className="text-xs text-muted mt-0.5">{subtitle}</div>}</div>
          <button className="btn-ghost !p-1.5" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </header>
        <div className="flex-1 overflow-y-auto">{children}</div>
      </aside>
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-[2px]" onClick={onClose} />
      <div role="dialog" aria-modal aria-label={title} className="relative w-full max-w-lg panel !bg-surface shadow-pop animate-rise">
        <header className="flex items-center justify-between px-5 py-4 border-b border-line">
          <h3 className="font-semibold">{title}</h3>
          <button className="btn-ghost !p-1.5" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </header>
        <div className="p-5 space-y-4">{children}</div>
        {footer && <footer className="flex justify-end gap-2 px-5 py-3 border-t border-line">{footer}</footer>}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <label className="block">
      <span className="text-xs font-medium text-muted">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-2xs text-faint">{hint}</span>}
    </label>
  );
}

export function KV({ k, v }: { k: ReactNode; v: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5 border-b border-line/60 last:border-0 text-sm">
      <span className="text-muted">{k}</span><span className="text-ink text-right min-w-0">{v}</span>
    </div>
  );
}

export function Note({ children, tone = "lav" }: { children: ReactNode; tone?: "lav" | "amber" | "rose" }) {
  return (
    <div className={clsx("flex gap-2 rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed",
      tone === "lav" && "bg-lav/8 text-muted border border-lav/20", tone === "amber" && "bg-amber/8 text-muted border border-amber/25",
      tone === "rose" && "bg-rose/8 text-muted border border-rose/25")}>
      <Info size={14} className={clsx("mt-0.5 shrink-0", `text-${tone}`)} /><div>{children}</div>
    </div>
  );
}
