import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, CornerUpRight, CircleCheckBig, ExternalLink, Lock, Clock3, RotateCcw } from "lucide-react";
import type { DeptOverview, Issue, QueryRow, Signal } from "../lib/types";
import { ago, ageLabel, catColor, date, plural } from "../lib/format";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { Badge, Confidence, ImpactBadge, Meter, PriorityBadge, Sparkline, StatusBadge, Trend, statusLabel } from "./ui";

export function SignalRow({ s, dense }: { s: Signal; dense?: boolean }) {
  const color = s.impact === "high" ? "rgb(var(--rose))" : s.impact === "medium" ? "rgb(var(--amber))" : "rgb(var(--azure))";
  return (
    <Link to={`/signals/${s.id}`} className="group block rounded-xl border border-transparent px-3 py-2.5 -mx-3 hover:border-line hover:bg-raised/60 transition">
      <div className="flex items-start gap-3">
        <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: color, boxShadow: `0 0 0 4px color-mix(in srgb, ${color} 18%, transparent)` }} />
        <div className="min-w-0 flex-1">
          <div className="text-sm font-medium leading-snug text-ink group-hover:text-lav transition-colors">{s.title}</div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
            <span className="tabular">{plural(s.occurrences, "mention")} · {plural(s.distinct_senders, "person", "people")}</span>
            {s.department && <span>{s.departments.length > 1 ? s.departments.join(", ") : s.department}</span>}
            <Trend trend={s.trend} />
            {s.state === "verified" ? <StatusBadge status="verified" /> : !dense && <Confidence value={s.confidence} compact />}
          </div>
        </div>
        {!dense && <Sparkline data={s.weekly_counts} color={color} width={72} height={26} />}
      </div>
    </Link>
  );
}

export function IssueLine({ i }: { i: Issue }) {
  return (
    <Link to={`/issues/${i.id}`} className="group flex items-start gap-3 py-2.5 border-b border-line/70 last:border-0">
      <div className="w-[62px] shrink-0 font-mono text-xs text-faint pt-0.5">{i.ref}</div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium leading-snug group-hover:text-lav">{i.title}</div>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
          <PriorityBadge priority={i.priority} /><StatusBadge status={i.status} />
          {i.department && <span>{i.department}</span>}
          <span>{i.assignee ?? <span className="text-amber">Unassigned</span>}</span>
          {i.overdue && <Badge tone="rose" icon={<Clock3 size={11} />}>Past due</Badge>}
          {i.escalation_level > 0 && <Badge tone="amber">Escalated ×{i.escalation_level}</Badge>}
        </div>
      </div>
      <span className="text-2xs text-faint whitespace-nowrap pt-0.5">{ago(i.updated_at)}</span>
    </Link>
  );
}

export function DeptLanes({ rows }: { rows: DeptOverview[] }) {
  const maxC = Math.max(1, ...rows.map((r) => r.concerns));
  const maxQ = Math.max(1, ...rows.map((r) => r.pending_queries));
  return (
    <div className="divide-y divide-line/70">
      <div className="grid grid-cols-[88px_1fr_1fr_70px_70px] gap-4 pb-2 eyebrow">
        <span>Dept</span><span>Student concerns</span><span>Pending queries</span><span className="text-right">Issues</span><span className="text-right">Signals</span>
      </div>
      {rows.map((r) => (
        <Link key={r.id} to={`/departments/${r.code}`} className="grid grid-cols-[88px_1fr_1fr_70px_70px] items-center gap-4 py-2.5 hover:bg-raised/50 rounded-lg -mx-2 px-2">
          <span className="font-semibold text-sm">{r.code}</span>
          <div className="flex items-center gap-2"><Meter value={r.concerns} max={maxC} color="bg-lav" /><span className="w-8 text-right text-xs tabular">{r.concerns}</span>
            <span className="w-14"><Trend value={r.concern_change} /></span></div>
          <div className="flex items-center gap-2"><Meter value={r.pending_queries} max={maxQ} color="bg-amber" /><span className="w-8 text-right text-xs tabular">{r.pending_queries}</span>
            <span className="w-14 text-2xs text-faint">{r.stale_queries ? `${r.stale_queries} >3d` : ""}</span></div>
          <span className="text-right text-sm tabular">{r.open_issues}</span>
          <span className="text-right text-sm tabular">{r.signals}{r.high_signals ? <span className="ml-1 text-2xs text-rose">({r.high_signals} high)</span> : null}</span>
        </Link>))}
    </div>
  );
}

const AI_STATE: Record<string, string> = {
  unanswered: "No reply detected", partially_answered: "Partially answered", needs_clarification: "You asked for clarification",
  answered: "Reply detected",
};

export function QueryItem({ q, canAct, onOpen, active }: { q: QueryRow; canAct: boolean; onOpen?: () => void; active?: boolean }) {
  const qc = useQueryClient();
  const set = useMutation({
    mutationFn: (status: string) => api.patch(`/api/queries/${q.id}`, { status }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["queries"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const urgency = q.age_hours > 72 ? "text-rose" : q.age_hours > 24 ? "text-amber" : "text-cyan";
  return (
    <div onClick={onOpen} className={clsx("group rounded-xl border px-4 py-3 transition", onOpen && "cursor-pointer",
      active ? "border-lav/50 bg-lav/5" : "border-line bg-surface hover:border-line-strong")}>
      <div className="flex items-start gap-3">
        <div className={clsx("w-11 shrink-0 text-center", urgency)}>
          <div className="font-display text-lg font-bold leading-none tabular">{ageLabel(q.age_hours)}</div>
          <div className="text-2xs text-faint mt-0.5">waiting</div>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(q.category) }} />{q.subject ?? q.category_label}</Badge>
            <StatusBadge status={q.status} />
            {q.faq_key && <Badge tone="cyan">Asked repeatedly</Badge>}
            <span className="text-2xs text-faint">{AI_STATE[q.ai_state] ?? statusLabel(q.ai_state)}</span>
          </div>
          {q.visible ? <p className="mt-1.5 text-sm leading-snug text-ink">{q.text}</p>
            : <p className="mt-1.5 flex items-center gap-1.5 text-sm text-muted"><Lock size={12} />Question text visible only to the class's teachers</p>}
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 text-xs text-muted">
            {q.student && <span>{q.student}</span>}<span className="truncate">{q.conversation}</span>
            {q.assignee && <span>→ {q.assignee}</span>}
            {q.web_url && <a onClick={(e) => e.stopPropagation()} href={q.web_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-lav hover:underline">Open in Teams<ExternalLink size={11} /></a>}
          </div>
        </div>
      </div>
      {canAct && (
        <div className="mt-2.5 flex flex-wrap gap-1.5 pl-14" onClick={(e) => e.stopPropagation()}>
          {q.status !== "answered" && <button disabled={set.isPending} onClick={() => set.mutate("answered")} className="btn-outline !py-1 !px-2 text-xs"><Check size={13} />Answered</button>}
          {q.status !== "follow_up" && <button disabled={set.isPending} onClick={() => set.mutate("follow_up")} className="btn-outline !py-1 !px-2 text-xs"><CornerUpRight size={13} />Follow-up</button>}
          {q.status !== "resolved" && <button disabled={set.isPending} onClick={() => set.mutate("resolved")} className="btn-outline !py-1 !px-2 text-xs"><CircleCheckBig size={13} />Resolved</button>}
          {q.status !== "pending" && <button disabled={set.isPending} onClick={() => set.mutate("pending")} className="btn-ghost !py-1 !px-2 text-xs"><RotateCcw size={13} />Back to pending</button>}
        </div>)}
    </div>
  );
}

export function SignalCard({ s }: { s: Signal }) {
  const { setDrill } = useApp();
  void setDrill;
  return (
    <Link to={`/signals/${s.id}`} className="panel block p-4 hover:border-line-strong transition group">
      <div className="flex items-center gap-2">
        <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(s.category) }} />{s.category_label}</Badge>
        <ImpactBadge impact={s.impact} />
        <span className="ml-auto"><StatusBadge status={s.state} /></span>
      </div>
      <div className="mt-3 font-display font-semibold leading-snug group-hover:text-lav">{s.title}</div>
      <div className="mt-3 flex items-end justify-between gap-4">
        <div className="grid grid-cols-3 gap-4 text-xs">
          <div><div className="eyebrow">Mentions</div><div className="mt-0.5 font-semibold tabular text-ink">{s.occurrences}</div></div>
          <div><div className="eyebrow">People</div><div className="mt-0.5 font-semibold tabular text-ink">{s.distinct_senders}</div></div>
          <div><div className="eyebrow">Threads</div><div className="mt-0.5 font-semibold tabular text-ink">{s.distinct_conversations}</div></div>
        </div>
        <Sparkline data={s.weekly_counts} width={96} height={32} color={s.impact === "high" ? "rgb(var(--rose))" : "rgb(var(--lav))"} />
      </div>
      <div className="mt-3 flex items-center justify-between text-xs text-muted border-t border-line pt-2.5">
        <span>{s.departments.join(", ") || "—"} · first {date(s.first_seen)}</span>
        <span className="flex items-center gap-3"><Trend trend={s.trend} /><Confidence value={s.confidence} compact /></span>
      </div>
    </Link>
  );
}
