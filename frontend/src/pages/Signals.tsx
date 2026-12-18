import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Radar, ShieldCheck, XCircle, Eye, ArrowUpRight, Lightbulb, AlertTriangle } from "lucide-react";
import { useApi } from "../lib/app";
import { api, qs } from "../lib/api";
import type { MessageRef, Signal } from "../lib/types";
import { Badge, Confidence, Empty, ErrorState, ImpactBadge, KV, Note, PageHeader, PageSkeleton, Panel, Segmented, StatusBadge, Trend, Sparkline } from "../components/ui";
import { SignalCard } from "../components/widgets";
import { MessageCard } from "../components/MessageCard";
import { catColor, date, dateTime } from "../lib/format";

export function SignalList() {
  const [state, setState] = useState("detected,under_review,verified,promoted");
  const [category, setCategory] = useState("");
  const { data, isLoading, error } = useApi<{ items: Signal[]; can_review: boolean }>(["signals", state, category], `/api/signals${qs({ state, category })}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const cats = Array.from(new Map(data.items.map((s) => [s.category, s.category_label])).entries());
  const high = data.items.filter((s) => s.impact === "high");
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Silent Signals" title="Concerns that never reached anyone"
        subtitle="NexSight groups similar messages from different people and conversations into potential concerns. A signal is a detected pattern with evidence and a confidence level — not a verified incident until a person verifies it." />
      <div className="flex flex-wrap items-center gap-2">
        <Segmented value={state} onChange={setState} options={[
          { value: "detected,under_review,verified,promoted", label: "Active" }, { value: "detected", label: "Unreviewed" },
          { value: "verified", label: "Verified" }, { value: "dismissed", label: "Dismissed" }]} />
        <select className="input !w-auto !py-1.5" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
          <option value="">All categories</option>{cats.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <span className="ml-auto text-xs text-muted">{data.items.length} signals · {high.length} high impact</span>
      </div>
      {data.items.length ? (
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">{data.items.map((s) => <SignalCard key={s.id} s={s} />)}</div>
      ) : <Empty icon={<Radar size={18} />} title="No signals in this view">Patterns appear when several people raise a similar concern.</Empty>}
    </div>
  );
}

interface SignalDetailT extends Signal {
  evidence: MessageRef[]; evidence_visible: number; evidence_by_kind: Record<string, number>; can_review: boolean;
  can_promote: boolean; reviewed_by: string | null; uncertainty: string[];
}

export function SignalDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: s, isLoading, error } = useApi<SignalDetailT>(["signal", id], `/api/signals/${id}`);
  const [note, setNote] = useState("");
  const review = useMutation({ mutationFn: (state: string) => api.post(`/api/signals/${id}/review`, { state, note: note || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["signal", id] }); qc.invalidateQueries({ queryKey: ["signals"] }); setNote(""); } });
  const promote = useMutation({ mutationFn: () => api.post<{ issue_id: number }>(`/api/signals/${id}/promote`),
    onSuccess: (r) => { qc.invalidateQueries(); nav(`/issues/${r.issue_id}`); } });
  if (isLoading) return <PageSkeleton />;
  if (error || !s) return <ErrorState error={error} />;
  const hidden = s.evidence.length - s.evidence_visible;
  return (
    <div className="space-y-5">
      <Link to="/signals" className="btn-ghost -ml-3 text-xs"><ArrowLeft size={14} />Silent Signals</Link>
      <PageHeader eyebrow={<span className="inline-flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: catColor(s.category) }} />{s.category_label} · signal #{s.id}</span>}
        title={s.title}
        actions={<><StatusBadge status={s.state} /><ImpactBadge impact={s.impact} /></>} />
      <div className="grid grid-cols-1 xl:grid-cols-[1.5fr_1fr] gap-5">
        <div className="space-y-5 min-w-0">
          <Panel eyebrow="What NexSight detected" title="Pattern summary">
            <p className="text-sm leading-relaxed text-muted">{s.description}</p>
            <div className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div><div className="eyebrow">Occurrences</div><div className="font-display text-2xl font-bold tabular">{s.occurrences}</div></div>
              <div><div className="eyebrow">Distinct people</div><div className="font-display text-2xl font-bold tabular">{s.distinct_senders}</div></div>
              <div><div className="eyebrow">Conversations</div><div className="font-display text-2xl font-bold tabular">{s.distinct_conversations}</div></div>
              <div><div className="eyebrow">Trend</div><div className="mt-1.5"><Trend trend={s.trend} /></div></div>
            </div>
            <div className="mt-5 flex items-end gap-4">
              <div className="flex-1"><div className="eyebrow mb-1">Weekly occurrences (8 weeks)</div><Sparkline data={s.weekly_counts} width={420} height={56} color={s.impact === "high" ? "rgb(var(--rose))" : "rgb(var(--lav))"} /></div>
            </div>
          </Panel>
          <Panel eyebrow={`Evidence · ${s.evidence.length} messages`} title="Supporting conversations">
            {hidden > 0 && <div className="mb-3"><Note>{hidden} of {s.evidence.length} messages come from sources you are not authorised to read (e.g. insights-only student group chats). They contribute to the pattern count, but their text is never shown.</Note></div>}
            <ol className="relative space-y-3 border-l border-line pl-5">
              {s.evidence.map((m) => (
                <li key={m.id} className="relative"><span className="absolute -left-[25px] top-4 h-2.5 w-2.5 rounded-full border-2 border-surface bg-line-strong" /><MessageCard m={m} /></li>))}
            </ol>
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel eyebrow="Assessment" title="Confidence & uncertainty">
            <KV k="Confidence" v={<Confidence value={s.confidence} />} />
            <KV k="Potential impact" v={<ImpactBadge impact={s.impact} />} />
            <KV k="Department(s)" v={s.departments.join(", ") || "—"} />
            <KV k="First detected" v={date(s.first_seen)} />
            <KV k="Latest occurrence" v={dateTime(s.last_seen)} />
            <KV k="Sources" v={Object.entries(s.evidence_by_kind).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")} />
            <ul className="mt-4 space-y-2">{s.uncertainty.map((u, i) => (
              <li key={i} className="flex gap-2 text-xs text-muted"><AlertTriangle size={13} className="mt-0.5 shrink-0 text-amber" />{u}</li>))}</ul>
          </Panel>
          <Panel eyebrow="Suggested next action" title="What could help">
            <p className="flex gap-2 text-sm leading-relaxed"><Lightbulb size={16} className="mt-0.5 shrink-0 text-amber" />{s.suggested_action}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">{s.keywords.map((k) => <Badge key={k}>{k}</Badge>)}</div>
          </Panel>
          <Panel eyebrow="Human review" title={s.state === "verified" ? "Verified" : "Review this pattern"}>
            {s.reviewed_by && <p className="mb-3 text-xs text-muted">Last reviewed by <b className="text-ink">{s.reviewed_by}</b>{s.review_note ? `: “${s.review_note}”` : ""}</p>}
            {s.can_review ? (<>
              <textarea className="input min-h-[70px]" placeholder="Review note (what you checked, who confirmed it)…" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Review note" />
              <div className="mt-3 flex flex-wrap gap-2">
                <button className="btn-outline text-xs" disabled={review.isPending} onClick={() => review.mutate("under_review")}><Eye size={14} />Under review</button>
                <button className="btn-outline text-xs" disabled={review.isPending} onClick={() => review.mutate("verified")}><ShieldCheck size={14} className="text-mint" />Verify</button>
                <button className="btn-outline text-xs" disabled={review.isPending} onClick={() => review.mutate("dismissed")}><XCircle size={14} className="text-rose" />Dismiss</button>
              </div></>) : <p className="text-sm text-muted">Your role can view but not verify signals.</p>}
            <div className="mt-4 border-t border-line pt-4">
              {s.issue_id ? <Link to={`/issues/${s.issue_id}`} className="btn-primary w-full justify-center"><ArrowUpRight size={15} />Open linked issue</Link>
                : s.can_promote && <button className="btn-primary w-full justify-center" disabled={promote.isPending} onClick={() => promote.mutate()}><ArrowUpRight size={15} />Create issue from signal</button>}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
