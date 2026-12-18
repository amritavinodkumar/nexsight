import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import clsx from "clsx";
import { Hash, Users, User, Video, Search, ExternalLink, ShieldAlert, Lock } from "lucide-react";
import { useApi } from "../lib/app";
import { qs } from "../lib/api";
import { Avatar, Badge, Empty, ErrorState, Note, PageHeader, PageSkeleton, Skeleton } from "../components/ui";
import { ago, catColor, dateTime } from "../lib/format";

interface Conv { id: number; name: string; kind: string; department: string | null; subject: string | null; policy: string; access: string; messages: number; last_activity: string | null; web_url: string | null; is_demo: boolean }
interface Msg { id: number; parent_id: number | null; sender: string; sender_type: string; text: string | null; redacted: boolean; created_at: string; web_url: string | null;
  insight: { category: string; label: string; is_question: boolean; answer_state: string; urgency: number; confidence: number; injection_flag: boolean; subject: string | null; evidence: Record<string, string[]> } | null }

const KIND_ICON = { channel: Hash, group_chat: Users, one_on_one: User, meeting: Video } as Record<string, typeof Hash>;

export default function Conversations() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const focus = Number(params.get("m") || 0);
  const [filter, setFilter] = useState("");
  const convs = useApi<Conv[]>(["convs"], "/api/conversations");
  const groups = useMemo(() => {
    const g = new Map<string, Conv[]>();
    (convs.data ?? []).filter((c) => c.name.toLowerCase().includes(filter.toLowerCase()))
      .forEach((c) => { const k = c.department ?? "Institution"; g.set(k, [...(g.get(k) ?? []), c]); });
    return Array.from(g.entries());
  }, [convs.data, filter]);
  if (convs.isLoading) return <PageSkeleton />;
  if (convs.error) return <ErrorState error={convs.error} />;
  const current = convs.data?.find((c) => c.id === Number(id));
  return (
    <div className="space-y-4">
      <PageHeader eyebrow="Conversations" title="Authorised conversations"
        subtitle="Only conversations you are a Microsoft-authorised member of — or standard channels in departments you are responsible for, where the institution has approved access — appear here. Insights-only sources are never readable." />
      <div className="panel grid md:grid-cols-[300px_1fr] overflow-hidden h-[calc(100vh-230px)] min-h-[520px]">
        <aside className="border-r border-line flex flex-col min-h-0">
          <div className="p-3 border-b border-line"><div className="relative"><Search size={14} className="absolute left-2.5 top-2.5 text-faint" />
            <input className="input !pl-8" placeholder="Filter conversations" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter conversations" /></div></div>
          <div className="flex-1 overflow-y-auto p-2">
            {groups.map(([dept, list]) => (
              <div key={dept} className="mb-3">
                <div className="eyebrow px-2 py-1">{dept}</div>
                {list.map((c) => {
                  const Icon = KIND_ICON[c.kind] ?? Hash;
                  return (
                    <Link key={c.id} to={`/conversations/${c.id}`} className={clsx("flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm",
                      c.id === Number(id) ? "bg-raised text-ink font-medium" : "text-muted hover:bg-raised/60 hover:text-ink")}>
                      <Icon size={14} className="shrink-0" /><span className="truncate flex-1">{c.name.replace(/^\w+ · /, "")}</span>
                      <span className="text-2xs text-faint tabular">{c.messages}</span>
                    </Link>);
                })}
              </div>))}
          </div>
        </aside>
        <section className="flex flex-col min-h-0">
          {current ? <Thread conv={current} focus={focus} /> : <Empty title="Select a conversation">Messages show NexSight's classification inline so you can see why something was flagged.</Empty>}
        </section>
      </div>
    </div>
  );
}

function Thread({ conv, focus }: { conv: Conv; focus: number }) {
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const { data, isLoading, error } = useApi<Msg[]>(["msgs", conv.id, cat, q], `/api/conversations/${conv.id}/messages${qs({ category: cat, q })}`);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!data) return;
    const el = focus ? document.getElementById(`m-${focus}`) : null;
    if (el) el.scrollIntoView({ block: "center" }); else ref.current?.scrollTo({ top: ref.current.scrollHeight });
  }, [data, focus]);
  const roots = (data ?? []).filter((m) => !m.parent_id || !(data ?? []).some((x) => x.id === m.parent_id));
  const replies = (pid: number) => (data ?? []).filter((m) => m.parent_id === pid);
  return (<>
    <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
      <div className="min-w-0 mr-auto"><div className="font-semibold truncate">{conv.name}</div>
        <div className="text-2xs text-faint">{conv.kind.replace("_", " ")} · access: {conv.access} · {conv.messages} messages · active {ago(conv.last_activity)}</div></div>
      {conv.is_demo && <Badge tone="amber">Simulated</Badge>}
      {conv.web_url && <a className="btn-ghost text-xs" href={conv.web_url} target="_blank" rel="noreferrer">Open in Teams<ExternalLink size={12} /></a>}
      <select className="input !w-auto !py-1 text-xs" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category">
        <option value="">All messages</option>{["academic_question", "assignment", "examination", "timetable", "infrastructure", "administrative", "communication_gap", "student_welfare", "faculty_concern", "harassment", "scam"].map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
      </select>
      <input className="input !w-40 !py-1 text-xs" placeholder="Search text" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search messages" />
    </header>
    <div ref={ref} className="flex-1 overflow-y-auto p-4 space-y-4">
      {isLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}
      {error && <ErrorState error={error} />}
      {roots.map((m) => (
        <div key={m.id}>
          <Bubble m={m} focus={focus === m.id} />
          {replies(m.id).length > 0 && <div className="ml-10 mt-2 space-y-2 border-l-2 border-line pl-3">{replies(m.id).map((r) => <Bubble key={r.id} m={r} focus={focus === r.id} />)}</div>}
        </div>))}
      {data && !data.length && <Empty title="No messages match" />}
    </div>
    <div className="border-t border-line px-4 py-2"><Note>NexSight is read-only. It never posts or replies in Teams on anyone's behalf.</Note></div>
  </>);
}

function Bubble({ m, focus }: { m: Msg; focus: boolean }) {
  const ins = m.insight;
  const flagged = ins && ["harassment", "bullying", "scam", "suspicious"].includes(ins.category);
  return (
    <div id={`m-${m.id}`} className={clsx("flex gap-3 rounded-xl p-2 -m-2", focus && "bg-lav/8 ring-1 ring-lav/40")}>
      <Avatar name={m.sender} size={30} tone={m.sender_type === "faculty" ? "cyan" : m.sender_type === "student" ? "azure" : "neutral"} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-2"><span className="text-sm font-semibold">{m.sender}</span>
          <span className="text-2xs text-faint">{m.sender_type} · {dateTime(m.created_at)}</span></div>
        {m.redacted ? <p className="mt-1 flex items-center gap-1 text-sm text-faint"><Lock size={12} />Removed by retention policy</p>
          : <p className={clsx("mt-1 text-sm leading-relaxed", flagged && "rounded-lg border border-rose/25 bg-rose/5 px-2 py-1")}>{m.text}</p>}
        {ins && ins.category !== "general" && (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-2xs" title={Object.entries(ins.evidence).map(([k, v]) => `${k}: ${v.join(", ")}`).join("\n")}>
            <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(ins.category) }} />{ins.label}</Badge>
            {ins.is_question && <Badge tone={ins.answer_state === "answered" ? "mint" : ins.answer_state === "unanswered" ? "amber" : "lav"}>{ins.answer_state.replace(/_/g, " ")}</Badge>}
            {ins.subject && <span className="text-faint">{ins.subject}</span>}
            {ins.urgency >= 0.5 && <Badge tone="rose">Urgent language</Badge>}
            {ins.injection_flag && <Badge tone="rose" icon={<ShieldAlert size={10} />}>Instruction-like text — ignored by NexSight AI</Badge>}
            <span className="text-faint">conf. {Math.round(ins.confidence * 100)}%</span>
          </div>)}
      </div>
    </div>
  );
}
