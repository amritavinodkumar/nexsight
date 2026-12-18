import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowLeft, ShieldAlert, Eye, EyeOff, Link2, Lock } from "lucide-react";
import { useApi } from "../lib/app";
import { api, qs } from "../lib/api";
import { Badge, Confidence, Empty, ErrorState, Field, KV, Note, PageHeader, PageSkeleton, Panel, Segmented, StatusBadge } from "../components/ui";
import { dateTime, titleCase } from "../lib/format";

interface Inc { id: number; domain: string; kind: string; severity: string; confidence: number; status: string; department: string | null; conversation_kind: string; created_at: string; summary: string; message_count: number; review_notes: string | null }

const sevTone = (s: string) => (s === "high" ? "rose" : s === "medium" ? "amber" : "neutral") as "rose" | "amber" | "neutral";

export function SecurityList() {
  const [status, setStatus] = useState("flagged,under_review");
  const { data, isLoading, error } = useApi<{ items: Inc[]; domains: string[] }>(["incidents", status], `/api/security/incidents${qs({ status })}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={<span className="inline-flex items-center gap-1.5"><Lock size={11} />Restricted</span>} title="Security intelligence"
        subtitle={`Your role can review: ${data.domains.map((d) => (d === "conduct" ? "conduct (harassment, bullying, threats)" : "scams & phishing")).join(" and ")}.`} />
      <Note tone="rose">These are <b>potential</b> incidents detected from context, for human verification only. NexSight never accuses or acts against individuals, and flags must not be used for automatic disciplinary decisions. Opening an incident is recorded in the audit log.</Note>
      <Segmented value={status} onChange={setStatus} options={[{ value: "flagged,under_review", label: "Open" }, { value: "flagged", label: "Unreviewed" },
        { value: "confirmed,referred", label: "Confirmed / referred" }, { value: "false_positive", label: "False positives" }, { value: "", label: "All" }]} />
      {data.items.length ? (
        <div className="grid gap-3 lg:grid-cols-2">{data.items.map((x) => (
          <Link key={x.id} to={`/security/${x.id}`} className={clsx("panel p-4 hover:border-line-strong border-l-4", x.severity === "high" ? "border-l-rose" : x.severity === "medium" ? "border-l-amber" : "border-l-line")}>
            <div className="flex items-center gap-2"><ShieldAlert size={15} className={x.severity === "high" ? "text-rose" : "text-amber"} />
              <span className="font-semibold capitalize">{x.kind.replace(/_/g, " ")}</span><Badge tone={x.domain === "scam" ? "azure" : "lav"}>{x.domain}</Badge>
              <span className="ml-auto"><StatusBadge status={x.status} /></span></div>
            <p className="mt-2 text-sm text-muted line-clamp-2">{x.summary}</p>
            <div className="mt-3 flex items-center gap-3 text-xs text-muted"><Badge tone={sevTone(x.severity)}>{titleCase(x.severity)} severity</Badge><Confidence value={x.confidence} compact />
              <span>{x.department ?? "—"} · {x.conversation_kind.replace("_", " ")}</span><span className="ml-auto">{dateTime(x.created_at)}</span></div>
          </Link>))}</div>) : <Empty icon={<ShieldAlert size={18} />} title="Nothing in this queue" />}
    </div>
  );
}

interface IncDetail extends Inc { messages: { id: number; sender: string; text: string; created_at: string; conversation: string }[];
  rationale: { matched_language?: string[]; repeated?: boolean; mitigating_context?: string[]; reasons?: string[]; urls?: { url: string; host: string; risk: number; reasons: string[] }[] };
  subject: string | null; target: string | null; reviewer: string | null; can_review: boolean }

export function SecurityDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const { data: x, isLoading, error } = useApi<IncDetail>(["incident", id], `/api/security/incidents/${id}`);
  const [reveal, setReveal] = useState(false);
  const [notes, setNotes] = useState("");
  const review = useMutation({ mutationFn: (status: string) => api.post(`/api/security/incidents/${id}/review`, { status, notes }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["incident", id] }); qc.invalidateQueries({ queryKey: ["incidents"] }); setNotes(""); } });
  if (isLoading) return <PageSkeleton />;
  if (error || !x) return <ErrorState error={error} />;
  const r = x.rationale;
  return (
    <div className="space-y-5">
      <Link to="/security" className="btn-ghost -ml-3 text-xs"><ArrowLeft size={14} />Security intelligence</Link>
      <PageHeader eyebrow={<span className="inline-flex items-center gap-1.5"><Lock size={11} />Restricted · incident #{x.id}</span>}
        title={<span className="capitalize">Potential {x.kind.replace(/_/g, " ")}</span>} actions={<><Badge tone={sevTone(x.severity)}>{titleCase(x.severity)} severity</Badge><StatusBadge status={x.status} /></>} />
      <div className="grid grid-cols-1 xl:grid-cols-[1.4fr_1fr] gap-5">
        <div className="space-y-5 min-w-0">
          <Panel eyebrow="Why this was flagged" title="Contextual analysis">
            <p className="text-sm text-muted">{x.summary}</p>
            {r.matched_language && r.matched_language.length > 0 && <div className="mt-3"><div className="eyebrow mb-1">Language signals</div><div className="flex flex-wrap gap-1.5">{r.matched_language.map((w) => <Badge key={w} tone="rose">{w}</Badge>)}</div></div>}
            {r.reasons && <ul className="mt-3 space-y-1 text-sm">{r.reasons.map((s) => <li key={s} className="text-muted">• {s}</li>)}</ul>}
            {r.urls && r.urls.length > 0 && <div className="mt-3 space-y-2">{r.urls.map((u) => (
              <div key={u.url} className="rounded-lg border border-line p-2.5 text-xs"><div className="flex items-center gap-2 font-mono text-ink"><Link2 size={12} />{u.host}<span className="ml-auto text-rose">risk {Math.round(u.risk * 100)}%</span></div>
                <div className="mt-1 text-muted">{u.reasons.join(" · ")}</div></div>))}</div>}
            {r.repeated !== undefined && <p className="mt-3 text-sm text-muted">Repeated toward the same person within 14 days: <b className="text-ink">{r.repeated ? "yes" : "no"}</b></p>}
            {r.mitigating_context && r.mitigating_context.length > 0 && <div className="mt-3"><Note>Mitigating context considered: {r.mitigating_context.join("; ")}</Note></div>}
          </Panel>
          <Panel eyebrow={`${x.messages.length} message(s)`} title="Flagged content" action={
            <button className="btn-outline text-xs" onClick={() => setReveal(!reveal)}>{reveal ? <EyeOff size={13} /> : <Eye size={13} />}{reveal ? "Hide" : "Reveal for review"}</button>}>
            <div className="space-y-2">{x.messages.map((m) => (
              <div key={m.id} className="rounded-xl border border-line p-3">
                <div className="flex text-2xs text-faint"><span>{m.conversation}</span><span className="ml-auto">{dateTime(m.created_at)}</span></div>
                <p className={clsx("mt-1.5 text-sm transition", !reveal && "blur-[5px] select-none")} aria-hidden={!reveal}>{m.text}</p>
                {reveal && <div className="mt-1 text-2xs text-faint">Sender: {m.sender}</div>}
              </div>))}</div>
            <p className="mt-2 text-2xs text-faint">Content is blurred by default to limit unnecessary exposure.</p>
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel eyebrow="Context" title="Details">
            <KV k="Domain" v={x.domain} /><KV k="Confidence" v={<Confidence value={x.confidence} />} />
            <KV k="Department" v={x.department ?? "—"} /><KV k="Source" v={x.conversation_kind.replace("_", " ")} />
            {x.domain === "conduct" && <><KV k="Sender" v={reveal ? x.subject ?? "—" : "hidden"} /><KV k="Directed at" v={reveal ? x.target ?? "—" : "hidden"} /></>}
            <KV k="Detected" v={dateTime(x.created_at)} />{x.reviewer && <KV k="Reviewer" v={x.reviewer} />}
          </Panel>
          <Panel eyebrow="Human verification" title="Record review outcome">
            {x.review_notes && <p className="mb-3 rounded-lg bg-raised p-2.5 text-sm text-muted">{x.review_notes}</p>}
            {x.can_review ? (<>
              <Field label="Review notes (required)"><textarea className="input min-h-[80px]" value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
              <div className="mt-3 flex flex-wrap gap-2">
                {[["under_review", "Under review"], ["confirmed", "Confirmed concern"], ["referred", "Referred to policy process"], ["false_positive", "False positive"]].map(([s, l]) => (
                  <button key={s} className="btn-outline text-xs" disabled={notes.length < 3 || review.isPending} onClick={() => review.mutate(s)}>{l}</button>))}
              </div>
              <p className="mt-3 text-2xs text-faint">Recording an outcome does not trigger any action against a person. Follow your institution's policy.</p>
            </>) : <p className="text-sm text-muted">Your role can view but not record review outcomes.</p>}
          </Panel>
        </div>
      </div>
    </div>
  );
}
