import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Sparkles, Inbox } from "lucide-react";
import { useApi, useApp, useMe } from "../lib/app";
import { qs } from "../lib/api";
import type { QueryRow, QuerySummary } from "../lib/types";
import { Badge, Empty, ErrorState, Note, PageHeader, PageSkeleton, Panel, Segmented } from "../components/ui";
import { QueryItem } from "../components/widgets";
import { Donut, ResponseTrend, donutColor } from "../components/charts";

export default function Queries() {
  const { data: me } = useMe();
  const { askAssistant } = useApp();
  const [params] = useSearchParams();
  const leadership = me && ["institution", "division", "department"].includes(me.scope.insight_scope);
  const [status, setStatus] = useState("pending,follow_up");
  const [subject, setSubject] = useState("");
  const [mine, setMine] = useState(!leadership);
  const [faq, setFaq] = useState("");
  const focus = Number(params.get("focus") || 0);
  const { data, isLoading, error } = useApi<{ items: QueryRow[]; summary: QuerySummary; daily_summary: string }>(
    ["queries", status, subject, mine, faq], `/api/queries${qs({ status, subject, mine, faq, days: 90 })}`);
  const subjects = useMemo(() => data?.summary.by_subject.map((s) => s.name) ?? [], [data]);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const items = [...data.items].sort((a, b) => (a.id === focus ? -1 : b.id === focus ? 1 : 0));
  const canAct = (q: QueryRow) => q.assignee_id === me?.user.id || !!me?.teaching.some((t) => t.conversation_id === q.conversation_id);
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Student–teacher communication" title={leadership && !mine ? "Student query desk" : "Your student queries"}
        subtitle={data.daily_summary}
        actions={<>
          {leadership && me?.teaching.length ? <Segmented value={mine ? "mine" : "all"} onChange={(v) => setMine(v === "mine")} options={[{ value: "all", label: "Department" }, { value: "mine", label: "Mine" }]} /> : null}
          <button className="btn-outline" onClick={() => askAssistant("Which questions have been unanswered for several days?")}><Sparkles size={15} className="text-lav" />Ask</button>
        </>} />
      <div className="grid grid-cols-1 xl:grid-cols-[1fr_340px] gap-5">
        <div className="space-y-3 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Segmented value={status} onChange={setStatus} options={[
              { value: "pending,follow_up", label: `Needs attention · ${data.summary.pending + data.summary.follow_up}` },
              { value: "pending", label: "Pending" }, { value: "follow_up", label: "Follow-up" },
              { value: "answered", label: "Answered" }, { value: "resolved", label: "Resolved" }, { value: "", label: "All" }]} />
            <select className="input !w-auto !py-1.5" value={subject} onChange={(e) => setSubject(e.target.value)} aria-label="Subject">
              <option value="">All subjects</option>{subjects.map((s) => <option key={s}>{s}</option>)}
            </select>
            {faq && <button onClick={() => setFaq("")}><Badge tone="cyan">Repeated question filter ✕</Badge></button>}
          </div>
          {items.length ? items.map((q) => <QueryItem key={q.id} q={q} canAct={canAct(q)} active={q.id === focus} />)
            : <Empty icon={<Inbox size={18} />} title="Nothing here">No queries match this view.</Empty>}
        </div>
        <aside className="space-y-5">
          <Panel eyebrow="Subjects" title="Open by subject">
            <Donut data={data.summary.by_subject} centerLabel="open" height={160} />
            <ul className="mt-3 space-y-1 text-sm">{data.summary.by_subject.map((s, i) => (
              <li key={s.name}><button onClick={() => setSubject(s.name)} className="w-full flex items-center gap-2 hover:text-lav">
                <span className="h-2 w-2 rounded-full" style={{ background: donutColor(i) }} /><span className="flex-1 text-left text-muted truncate">{s.name}</span><span className="tabular font-semibold">{s.value}</span></button></li>))}</ul>
          </Panel>
          <Panel eyebrow="Frequently asked" title="Repeated questions">
            {data.summary.faqs.length ? <ul className="space-y-3">{data.summary.faqs.map((f) => (
              <li key={f.key}><button onClick={() => { setFaq(f.key); setStatus(""); }} className="text-left text-sm hover:text-lav">
                <span className="font-semibold">{f.subject}</span> <Badge tone="cyan">×{f.count}</Badge>
                {f.example && <span className="block text-muted line-clamp-2 mt-0.5">“{f.example}”</span>}</button></li>))}</ul>
              : <div className="text-sm text-muted">None detected.</div>}
          </Panel>
          <Panel eyebrow="Trend" title="Response trend"><ResponseTrend data={data.summary.weekly} height={180} /></Panel>
          <Note>States are inferred from Teams replies: <b>no reply detected</b>, <b>partially answered</b> (e.g. “I'll check”), <b>needs clarification</b>, or <b>reply detected</b>. Your status choices always override the AI.</Note>
        </aside>
      </div>
    </div>
  );
}
