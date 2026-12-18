import { Link } from "react-router-dom";
import clsx from "clsx";
import { Sparkles, ArrowRight, ShieldAlert, Radar, GraduationCap, Database, UserX, Activity, HeartHandshake, KanbanSquare, CheckCircle2 } from "lucide-react";
import { useApi, useApp, useMe } from "../lib/app";
import type { DeptOverview, Issue, Me, QueryRow, QuerySummary, Signal } from "../lib/types";
import { ActivityArea, Donut, HeatMatrix, IssueFlow, donutColor } from "../components/charts";
import { Badge, Empty, ErrorState, Figure, PageSkeleton, Panel, StatusBadge, Note, Trend } from "../components/ui";
import { DeptLanes, IssueLine, QueryItem, SignalRow } from "../components/widgets";
import { ago, catColor, dateTime, plural } from "../lib/format";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Dash = any;

const CAT_LABELS: Record<string, string> = {
  academic_question: "Academic question", examination: "Examination concern", assignment: "Assignment doubt",
  timetable: "Timetable issue", faculty_concern: "Faculty concern", student_welfare: "Student welfare",
  infrastructure: "Infrastructure problem", administrative: "Administrative issue", communication_gap: "Communication gap",
};

function greeting(me: Me) {
  const h = new Date().getHours();
  const part = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  const n = me.user.name.split(" ");
  return `${part}, ${n[0].endsWith(".") ? n.slice(0, 2).join(" ") : n[0]}`;
}

export default function Overview() {
  const { data: me } = useMe();
  const { days } = useApp();
  const { data, isLoading, error } = useApi<Dash>(["dashboard", days], `/api/dashboard?days=${days}`);
  if (!me) return null;
  if (me.experience === "unverified") return <Unverified me={me} />;
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  switch (data.experience) {
    case "institution": return <Leadership me={me} d={data} variant="institution" />;
    case "division": return <Leadership me={me} d={data} variant="division" />;
    case "department": return <DepartmentDesk me={me} d={data} />;
    case "teacher": return <TeacherWorkspace me={me} d={data} />;
    case "welfare": return <WelfareDesk me={me} d={data} />;
    case "operations": return <OperationsDesk me={me} d={data} />;
    case "it": return <PlatformDesk me={me} d={data} />;
    default: return null;
  }
}

/* ============================================================== shared briefing band */
function Briefing({ me, d, lens, children }: { me: Me; d: Dash; lens: string; children?: React.ReactNode }) {
  const { askAssistant } = useApp();
  return (
    <section className="relative overflow-hidden rounded-2xl border border-line bg-surface shadow-panel animate-rise">
      <div className="absolute inset-y-0 right-0 w-1/2 grid-bg opacity-50 [mask-image:linear-gradient(to_left,black,transparent)]" />
      <div className="relative grid lg:grid-cols-[1.35fr_1fr] gap-6 p-6">
        <div>
          <div className="flex items-center gap-2 eyebrow"><span className="h-1.5 w-1.5 rounded-full bg-cyan animate-pulseDot" />{lens} · briefing · {dateTime(d.generated_at)}</div>
          <h1 className="mt-2 text-[24px] font-bold">{greeting(me)}.</h1>
          <ul className="mt-3 space-y-1.5">
            {(d.narrative ?? []).map((s: string, i: number) => (
              <li key={i} className="flex gap-2.5 text-[14.5px] leading-relaxed text-muted"><span className="mt-2.5 h-1 w-3 shrink-0 rounded bg-lav/60" /><span>{s}</span></li>))}
          </ul>
          <button onClick={() => askAssistant(me.experience === "teacher" ? "Which student questions still need my attention?" : "Which matters require immediate attention?")}
            className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-lav hover:underline"><Sparkles size={14} />Ask what needs attention first<ArrowRight size={14} /></button>
        </div>
        {children && <div className="grid grid-cols-2 gap-x-6 gap-y-5 content-center lg:border-l lg:border-line lg:pl-6">{children}</div>}
      </div>
    </section>
  );
}

/* ============================================================== principal / director / dean */
function Leadership({ me, d, variant }: { me: Me; d: Dash; variant: "institution" | "division" }) {
  const { setDrill, days } = useApp();
  const cats = Object.keys(CAT_LABELS);
  const deps: DeptOverview[] = d.departments;
  return (
    <div className="space-y-5">
      <Briefing me={me} d={d} lens={variant === "institution" ? "Institution" : me.divisions.map((x) => x.name).join(", ") || "Division"}>
        <Figure label="Recurring concerns" value={d.signal_counts.total} sub={<>{d.signal_counts.high} high impact · {d.signal_counts.rising} rising</>} tone={d.signal_counts.high ? "rose" : undefined} />
        <Figure label="Open issues" value={d.issue_counts.open} sub={<>{d.issue_counts.awaiting_verification} need verification</>}
          onClick={() => setDrill({ title: "Open issues", kind: "issues", params: {} })} />
        <Figure label="Queries waiting" value={d.queries.pending + d.queries.follow_up} sub={<>oldest {Math.round(d.queries.oldest_pending_h / 24)} days</>} tone="amber"
          onClick={() => setDrill({ title: "Student queries waiting", kind: "queries", params: { status: "pending", days } })} />
        {d.security ? <Figure label="Security flags" value={d.security.open} sub={<>{d.security.high} high severity · restricted</>} tone={d.security.high ? "rose" : undefined} />
          : <Figure label="Median first response" value={d.queries.median_response_h != null ? `${d.queries.median_response_h}h` : "—"} sub="to student queries" />}
      </Briefing>

      {variant === "division" && (
        <Panel eyebrow="Division lens" title="Department comparison" action={<Link to="/departments" className="btn-ghost text-xs">Departments<ArrowRight size={13} /></Link>}>
          <DeptLanes rows={deps} />
        </Panel>)}

      <div className="grid grid-cols-1 xl:grid-cols-[1.6fr_1fr] gap-5">
        <Panel eyebrow={`Last ${days} days · student messages`} title="Where concerns are concentrated"
          action={<Link to="/pulse" className="btn-ghost text-xs">Institutional Pulse<ArrowRight size={13} /></Link>}>
          <HeatMatrix rows={d.matrix} categories={cats} labels={CAT_LABELS} />
          <p className="mt-3 text-2xs text-faint">Cells count student messages classified into each concern category. Select a cell to see the records behind it.</p>
        </Panel>
        <Panel eyebrow="Silent Signals" title="Emerging patterns" action={<Link to="/signals" className="btn-ghost text-xs">All<ArrowRight size={13} /></Link>}>
          {d.signals.length ? <div className="space-y-0.5">{d.signals.slice(0, 6).map((s: Signal) => <SignalRow key={s.id} s={s} />)}</div>
            : <Empty icon={<Radar size={18} />} title="No recurring concerns detected" />}
          <p className="mt-3 text-2xs text-faint">Detected patterns, not verified incidents, unless marked verified.</p>
        </Panel>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Panel eyebrow="Communication pulse" title="Activity and concern volume">
          <ActivityArea data={d.activity} keys={["messages", "concerns", "questions"]}
            onPick={(week) => setDrill({ title: `Concerns · week ending ${week}`, kind: "concerns", params: { week_end: week, days: 60 } })} />
        </Panel>
        <Panel eyebrow="Accountability" title="Issues opened vs resolved">
          <IssueFlow data={d.issue_flow} onPick={(status) => setDrill({ title: status ? "Resolved issues" : "Issues", kind: "issues", params: { status } })} />
        </Panel>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[1fr_1fr] gap-5">
        <Panel eyebrow="Needs a decision" title="Critical & unresolved" action={<Link to="/issues" className="btn-ghost text-xs">Issues<ArrowRight size={13} /></Link>}>
          {d.issues.length ? d.issues.slice(0, 6).map((i: Issue) => <IssueLine key={i.id} i={i} />) : <Empty title="No open issues" />}
        </Panel>
        {variant === "institution" ? (
          <Panel eyebrow="Departments" title="Concern change vs previous period">
            <div className="space-y-2.5">
              {[...deps].sort((a, b) => (b.concern_change ?? 0) - (a.concern_change ?? 0)).map((r) => (
                <Link to={`/departments/${r.code}`} key={r.id} className="flex items-center gap-3 rounded-lg px-2 py-1.5 -mx-2 hover:bg-raised/60">
                  <span className="w-14 text-sm font-semibold">{r.code}</span>
                  <span className="flex-1 text-xs text-muted truncate">{r.name}</span>
                  <span className="text-xs tabular text-muted">{r.concerns_prev} → <b className="text-ink">{r.concerns}</b></span>
                  <span className="w-16 text-right"><Trend value={r.concern_change} /></span>
                </Link>))}
            </div>
            <p className="mt-3 text-2xs text-faint">Large percentages on small counts can mislead; check the absolute numbers.</p>
          </Panel>
        ) : (
          <Panel eyebrow="Concern mix" title="Categories across your division">
            <CategoryList cats={d.categories} />
          </Panel>)}
      </div>
    </div>
  );
}

function CategoryList({ cats }: { cats: { category: string; label: string; value: number }[] }) {
  const { setDrill, days } = useApp();
  const max = Math.max(1, ...cats.map((c) => c.value));
  return (
    <div className="space-y-2">
      {cats.map((c) => (
        <button key={c.category} onClick={() => setDrill({ title: c.label, kind: "concerns", params: { category: c.category, days } })}
          className="w-full flex items-center gap-3 text-left group">
          <span className="w-40 text-sm text-muted group-hover:text-ink truncate">{c.label}</span>
          <span className="flex-1 h-2 rounded-full bg-line/60 overflow-hidden"><span className="block h-full rounded-full" style={{ width: `${(c.value / max) * 100}%`, background: catColor(c.category) }} /></span>
          <span className="w-8 text-right text-sm tabular">{c.value}</span>
        </button>))}
    </div>
  );
}

/* ============================================================== HOD / coordinator */
function DepartmentDesk({ me, d }: { me: Me; d: Dash }) {
  const { setDrill, days } = useApp();
  const scopeDepts = me.departments.filter((x) => ["head", "coordinator"].includes(x.relation));
  const classes: any[] = d.classes ?? [];
  const maxClass = Math.max(1, ...classes.map((c) => c.total));
  return (
    <div className="space-y-5">
      <Briefing me={me} d={d} lens={scopeDepts.map((x) => x.name).join(" · ") || "Department"}>
        <Figure label="Pending queries" value={d.queries.pending + d.queries.follow_up} tone="amber"
          sub={<>{d.departments.reduce((a: number, x: DeptOverview) => a + x.stale_queries, 0)} waiting &gt; 3 days</>}
          onClick={() => setDrill({ title: "Pending student queries", kind: "queries", params: { status: "pending", days: 60 } })} />
        <Figure label="Recurring concerns" value={d.signal_counts.total} sub={<>{d.signal_counts.rising} rising or new</>} />
        <Figure label="Open issues" value={d.issue_counts.open} sub={<>{d.issue_counts.overdue} past due</>} tone={d.issue_counts.overdue ? "rose" : undefined} />
        <Figure label="Median first response" value={d.queries.median_response_h != null ? `${d.queries.median_response_h}h` : "—"} sub="to student queries" />
      </Briefing>

      <div className="grid grid-cols-1 xl:grid-cols-[1.25fr_1fr] gap-5">
        <Panel eyebrow="Class-wise" title="Concerns by class" action={<Badge>{days} days</Badge>}>
          {classes.length ? (
            <div className="space-y-4">
              {classes.map((c) => (
                <div key={c.class}>
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-semibold">{c.class}</span>
                    <span className="text-xs text-muted">{c.total} concerns{c.pending_queries ? ` · ${c.pending_queries} queries waiting` : ""}</span>
                  </div>
                  <div className="mt-1.5 flex h-3 overflow-hidden rounded-full bg-line/50" style={{ width: `${Math.max(18, (c.total / maxClass) * 100)}%` }}>
                    {Object.keys(CAT_LABELS).filter((k) => c[k]).map((k) => (
                      <button key={k} title={`${CAT_LABELS[k]}: ${c[k]}`} aria-label={`${c.class} ${CAT_LABELS[k]} ${c[k]}`}
                        onClick={() => setDrill({ title: `${c.class} · ${CAT_LABELS[k]}`, kind: "concerns", params: { category: k, days } })}
                        className="h-full hover:opacity-80" style={{ width: `${(c[k] / c.total) * 100}%`, background: `var(--x)`, ["--x" as string]: catVar(k) }} />))}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-3 text-2xs text-faint">
                    {Object.keys(CAT_LABELS).filter((k) => c[k]).sort((a, b) => c[b] - c[a]).slice(0, 4).map((k) => <span key={k}>{CAT_LABELS[k]} {c[k]}</span>)}
                  </div>
                </div>))}
            </div>) : <Empty title="No class activity in this period" />}
        </Panel>
        <Panel eyebrow="Silent Signals" title="Repeated concerns in your department" action={<Link to="/signals" className="btn-ghost text-xs">All<ArrowRight size={13} /></Link>}>
          {d.signals.length ? d.signals.slice(0, 6).map((s: Signal) => <SignalRow key={s.id} s={s} />) : <Empty title="Nothing recurring right now" />}
        </Panel>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[1.25fr_1fr] gap-5">
        <Panel eyebrow="Student queries" title="Oldest questions still waiting" action={<Link to="/queries" className="btn-ghost text-xs">Query desk<ArrowRight size={13} /></Link>}>
          <div className="space-y-2">{(d.pending_queries as QueryRow[]).slice(0, 5).map((q) => <QueryItem key={q.id} q={q} canAct={false} />)}</div>
        </Panel>
        <Panel eyebrow="Faculty response patterns" title="Who is carrying the query load">
          <table className="w-full text-sm">
            <thead><tr className="eyebrow text-left"><th className="pb-2 font-semibold">Faculty</th><th className="pb-2 text-right font-semibold">Open</th><th className="pb-2 text-right font-semibold">Responded</th><th className="pb-2 text-right font-semibold">Median</th></tr></thead>
            <tbody>{(d.faculty_response as any[]).map((f) => (
              <tr key={f.name} className="border-t border-line/70"><td className="py-2">{f.name}</td><td className="py-2 text-right tabular">{f.open}</td>
                <td className="py-2 text-right tabular text-muted">{f.responded}/{f.queries}</td><td className="py-2 text-right tabular text-muted">{f.median_response_h != null ? `${f.median_response_h}h` : "—"}</td></tr>))}
            </tbody>
          </table>
          <Note tone="amber">Descriptive only. Response time depends on timetables, leave, and whether questions were answered in class. NEXORA never treats a delay as negligence.</Note>
        </Panel>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Panel eyebrow="Accountability" title="Department issues" action={<Link to="/issues" className="btn-ghost text-xs">Issues<ArrowRight size={13} /></Link>}>
          {d.issues.length ? d.issues.map((i: Issue) => <IssueLine key={i.id} i={i} />) : <Empty title="No open issues" />}
        </Panel>
        <Panel eyebrow="Communication pulse" title="Weekly activity">
          <ActivityArea data={d.activity} keys={["messages", "concerns", "questions"]} height={250}
            onPick={(week) => setDrill({ title: `Concerns · week ending ${week}`, kind: "concerns", params: { week_end: week, days: 60 } })} />
        </Panel>
      </div>
    </div>
  );
}
const catVar = (k: string) => ({ academic_question: "rgb(var(--azure))", examination: "rgb(var(--lav))", assignment: "#8b7cf6",
  timetable: "rgb(var(--cyan))", faculty_concern: "#7dd3fc", student_welfare: "rgb(var(--rose))", infrastructure: "rgb(var(--amber))",
  administrative: "#c4a484", communication_gap: "rgb(var(--mint))" } as Record<string, string>)[k];

/* ============================================================== teacher */
function TeacherWorkspace({ me, d }: { me: Me; d: Dash }) {
  const q: QuerySummary = d.queries;
  const pending: QueryRow[] = d.pending_queries;
  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-line bg-surface p-6 shadow-panel animate-rise relative overflow-hidden">
        <div className="absolute -right-10 -top-10 h-48 w-48 rounded-full bg-lav/10 blur-2xl" />
        <div className="relative flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-2xl">
            <div className="eyebrow flex items-center gap-2"><GraduationCap size={13} />Your attention today</div>
            <h1 className="mt-2 text-[24px] font-bold">{greeting(me)}.</h1>
            <p className="mt-2 text-[17px] leading-relaxed text-ink/90">{d.daily_summary}</p>
            {(d.narrative as string[]).slice(1).map((s, i) => <p key={i} className="mt-1 text-sm text-muted">{s}</p>)}
          </div>
          <div className="flex gap-8">
            <Figure label="Pending" value={q.pending} tone="amber" />
            <Figure label="Follow-up" value={q.follow_up} tone="lav" />
            <Figure label="Resolved (60d)" value={q.resolved} tone="mint" />
          </div>
        </div>
        <div className="relative mt-5 flex flex-wrap gap-2">
          {(d.teaching as any[]).map((t) => (
            <span key={t.subject + t.class} className="inline-flex items-center gap-2 rounded-lg border border-line bg-raised px-2.5 py-1 text-xs">
              <span className="font-semibold">{t.subject}</span><span className="text-faint">{t.class}</span>
              {t.pending > 0 && <span className="rounded bg-amber/15 px-1 font-bold text-amber tabular">{t.pending}</span>}
            </span>))}
        </div>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5">
        <Panel eyebrow="Queue · oldest first" title="Student questions that may need you" action={<Link to="/queries" className="btn-ghost text-xs">Open query desk<ArrowRight size={13} /></Link>}>
          {pending.length ? <div className="space-y-2">{pending.slice(0, 7).map((x) => <QueryItem key={x.id} q={x} canAct />)}</div>
            : <Empty icon={<CheckCircle2 size={18} />} title="You're all caught up">No student questions currently appear to need your response.</Empty>}
          {pending.length > 7 && <Link to="/queries" className="mt-3 inline-flex text-sm text-lav hover:underline">+{pending.length - 7} more in the query desk</Link>}
          <p className="mt-3 text-2xs text-faint">NEXORA infers “may need a response” from the conversation. Mark items when you've answered in class or elsewhere — it never replies on your behalf.</p>
        </Panel>
        <div className="space-y-5">
          <Panel eyebrow="Distribution" title="What students are asking about">
            <div className="grid grid-cols-[150px_1fr] items-center gap-4">
              <Donut data={q.by_category} centerLabel="open" height={150} />
              <ul className="space-y-1.5 text-sm">{q.by_category.map((c, i) => (
                <li key={c.name} className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: donutColor(i) }} /><span className="text-muted flex-1 truncate">{c.name}</span><span className="tabular font-semibold">{c.value}</span></li>))}
              </ul>
            </div>
            <div className="mt-4 grid grid-cols-4 gap-2">
              {q.age_buckets.map((b) => (
                <div key={b.name} className="rounded-lg bg-raised p-2 text-center"><div className="font-display text-lg font-bold tabular">{b.value}</div><div className="text-2xs text-faint">{b.name}</div></div>))}
            </div>
          </Panel>
          <Panel eyebrow="Repeated questions" title="Asked more than once">
            {q.faqs.length ? <ul className="space-y-3">{q.faqs.map((f) => (
              <li key={f.key} className="text-sm"><div className="flex items-center gap-2"><Badge tone="cyan">×{f.count}</Badge><span className="font-medium">{f.subject}</span>{f.open > 0 && <span className="text-2xs text-amber">{f.open} open</span>}</div>
                {f.example && <p className="mt-1 text-muted line-clamp-2">“{f.example}”</p>}</li>))}</ul>
              : <Empty title="No repeated questions" />}
            {q.faqs.length > 0 && <Note>A single clarification post in the class channel often answers a repeated question for everyone.</Note>}
          </Panel>
          <Panel eyebrow="Assigned to you" title="Institutional issues">
            {d.issues.length ? d.issues.map((i: Issue) => <IssueLine key={i.id} i={i} />) : <Empty title="No issues assigned" />}
          </Panel>
        </div>
      </div>
      {d.signals.length > 0 && (
        <Panel eyebrow="In your classes" title="Patterns NEXORA noticed">
          <div className="grid md:grid-cols-2 gap-x-8">{d.signals.slice(0, 6).map((s: Signal) => <SignalRow key={s.id} s={s} />)}</div>
        </Panel>)}
    </div>
  );
}

/* ============================================================== welfare officer */
function WelfareDesk({ me, d }: { me: Me; d: Dash }) {
  return (
    <div className="space-y-5">
      <Briefing me={me} d={d} lens="Student welfare">
        <Figure label="Conduct flags" value={d.incidents.filter((x: any) => x.status === "flagged").length} sub="awaiting first review" tone="rose" />
        <Figure label="Welfare patterns" value={d.signals.length} sub="across all departments" />
      </Briefing>
      <Note tone="rose">Restricted workspace. Flags indicate language that <b>may</b> warrant a sensitive, human-led follow-up. They are not findings and must never be used for automatic disciplinary decisions. Every view is audited.</Note>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel eyebrow="Restricted" title="Potential conduct incidents" action={<Link to="/security" className="btn-ghost text-xs">Review queue<ArrowRight size={13} /></Link>}>
          {d.incidents.length ? d.incidents.map((x: any) => (
            <Link key={x.id} to={`/security/${x.id}`} className="flex items-start gap-3 py-3 border-b border-line/70 last:border-0 group">
              <ShieldAlert size={16} className={clsx("mt-0.5", x.severity === "high" ? "text-rose" : "text-amber")} />
              <div className="flex-1 min-w-0"><div className="text-sm font-medium capitalize group-hover:text-lav">{x.kind.replace(/_/g, " ")} · {x.department}</div>
                <div className="text-xs text-muted line-clamp-2 mt-0.5">{x.summary}</div></div>
              <StatusBadge status={x.status} />
            </Link>)) : <Empty title="No conduct flags" />}
        </Panel>
        <Panel eyebrow="Patterns" title="Wellbeing signals">
          {d.signals.length ? d.signals.map((s: Signal) => <SignalRow key={s.id} s={s} />) : <Empty icon={<HeartHandshake size={18} />} title="No wellbeing patterns detected" />}
        </Panel>
      </div>
      <Panel eyebrow="Follow-through" title="Welfare issues">{d.issues.length ? d.issues.map((i: Issue) => <IssueLine key={i.id} i={i} />) : <Empty title="No open welfare issues" />}</Panel>
    </div>
  );
}

/* ============================================================== administrative officer */
function OperationsDesk({ me, d }: { me: Me; d: Dash }) {
  const cols = ["new", "awaiting_verification", "verified", "assigned", "in_progress"];
  return (
    <div className="space-y-5">
      <Briefing me={me} d={d} lens="Operations">
        {d.by_status.filter((x: any) => cols.includes(x.status)).slice(0, 4).map((x: any) => <Figure key={x.status} label={x.status.replace(/_/g, " ")} value={x.value} />)}
      </Briefing>
      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-5">
        {cols.map((c) => (
          <div key={c} className="rounded-2xl border border-line bg-sunken/50 p-3 min-h-[200px]">
            <div className="flex items-center justify-between px-1 mb-2"><StatusBadge status={c} /><span className="text-xs text-faint tabular">{d.issues.filter((i: Issue) => i.status === c).length}</span></div>
            <div className="space-y-2">{d.issues.filter((i: Issue) => i.status === c).map((i: Issue) => (
              <Link key={i.id} to={`/issues/${i.id}`} className="block rounded-xl border border-line bg-surface p-3 hover:border-line-strong">
                <div className="font-mono text-2xs text-faint">{i.ref} · {i.department}</div>
                <div className="mt-1 text-sm font-medium leading-snug">{i.title}</div>
                <div className="mt-2 flex items-center justify-between text-2xs text-muted"><span>{i.assignee ?? "Unassigned"}</span><span>{ago(i.updated_at)}</span></div>
              </Link>))}</div>
          </div>))}
      </div>
      <Panel eyebrow="Throughput" title="Issues opened vs resolved"><IssueFlow data={d.issue_flow} /></Panel>
    </div>
  );
}

/* ============================================================== IT administrator */
function PlatformDesk({ me, d }: { me: Me; d: Dash }) {
  return (
    <div className="space-y-5">
      <Briefing me={me} d={d} lens="Platform">
        <Figure label="Data sources" value={d.sources.length} sub={d.sources.some((s: any) => s.is_demo) ? "includes simulated sources" : "Microsoft Teams"} />
        <Figure label="Unverified staff" value={d.unverified_users} sub="role mapping pending" tone={d.unverified_users ? "amber" : undefined} />
        <Figure label="Scam flags" value={d.incidents.length} sub="phishing, impersonation, fraud" tone={d.incidents.length ? "rose" : undefined} />
        <Figure label="Audit events" value={d.audit_24h} sub="last 24 hours" />
      </Briefing>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel eyebrow="Synchronisation" title="Data sources" action={<Link to="/admin/sources" className="btn-ghost text-xs">Manage<ArrowRight size={13} /></Link>}>
          {d.sources.map((s: any) => (
            <div key={s.id} className="flex items-center gap-3 py-2.5 border-b border-line/70 last:border-0">
              <Database size={16} className="text-cyan" />
              <div className="flex-1 min-w-0"><div className="text-sm font-medium truncate">{s.name}</div><div className="text-xs text-muted">{s.kind.replace("_", " ")} · {s.mode} · last sync {ago(s.last_synced_at)}</div></div>
              {s.is_demo && <Badge tone="amber">Simulated</Badge>}<StatusBadge status={s.status === "idle" ? "resolved" : s.status} />
            </div>))}
          <div className="mt-4 eyebrow">Recent runs</div>
          <div className="mt-2 space-y-1.5">{d.runs.map((r: any) => (
            <div key={r.id} className="flex items-center gap-3 text-xs text-muted"><Activity size={12} /><span>{dateTime(r.started_at)}</span><span>{r.trigger}</span><span className="ml-auto">{r.status}</span><span>{r.messages_new} new</span></div>))}
            {!d.runs.length && <div className="text-xs text-faint">No runs yet — use “Sync now” on a source.</div>}</div>
        </Panel>
        <Panel eyebrow="Restricted" title="Potential scams & phishing" action={<Link to="/security" className="btn-ghost text-xs">Review<ArrowRight size={13} /></Link>}>
          {d.incidents.map((x: any) => (
            <Link key={x.id} to={`/security/${x.id}`} className="flex items-start gap-3 py-2.5 border-b border-line/70 last:border-0 group">
              <ShieldAlert size={16} className={x.severity === "high" ? "text-rose mt-0.5" : "text-amber mt-0.5"} />
              <div className="min-w-0 flex-1"><div className="text-sm font-medium capitalize group-hover:text-lav">{x.kind.replace(/_/g, " ")}</div><div className="text-xs text-muted line-clamp-1">{x.summary}</div></div>
              <StatusBadge status={x.status} />
            </Link>))}
        </Panel>
      </div>
      <Panel eyebrow="Identity" title="Role mapping">
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted">
          <KanbanSquare size={16} />{plural(d.unverified_users, "staff account")} without a verified role mapping.
          <Link to="/admin" className="btn-outline text-xs ml-auto">Open identity administration<ArrowRight size={13} /></Link>
        </div>
      </Panel>
    </div>
  );
}

/* ============================================================== unverified */
function Unverified({ me }: { me: Me }) {
  return (
    <div className="max-w-2xl mx-auto mt-6 panel p-8 animate-rise">
      <div className="grid h-12 w-12 place-items-center rounded-xl bg-amber/12 text-amber border border-amber/25"><UserX size={22} /></div>
      <h1 className="mt-4 text-2xl font-bold">Your access is awaiting verification</h1>
      <p className="mt-2 text-muted leading-relaxed">You signed in successfully as <b className="text-ink">{me.user.name}</b>, but NEXORA could not map your
        Microsoft identity to an institutional role. None of your Entra ID app roles or group memberships match a role mapping
        configured by your administrator, so no institutional data is shown.</p>
      <ul className="mt-5 space-y-2 text-sm text-muted">
        <li>• An IT administrator can assign your role and departments in <b className="text-ink">Administration → Users &amp; roles</b>.</li>
        <li>• Alternatively, they can map one of your Microsoft groups to a NEXORA role.</li>
        <li>• Sign in again after the mapping is updated.</li>
      </ul>
      <div className="mt-6 rounded-xl bg-raised p-4 text-xs text-muted">Signed in as {me.user.email} · authentication: {me.auth_method === "demo" ? "demonstration identity" : "Microsoft Entra ID"}</div>
    </div>
  );
}
