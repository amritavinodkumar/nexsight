import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useApi, useApp, useMe } from "../lib/app";
import type { DeptOverview, Issue, QuerySummary, Signal } from "../lib/types";
import { ActivityArea, CategoryBars } from "../components/charts";
import { Empty, ErrorState, Figure, PageHeader, PageSkeleton, Panel, Trend, Note } from "../components/ui";
import { IssueLine, SignalRow } from "../components/widgets";

export function DepartmentList() {
  const { days } = useApp();
  const { data, isLoading, error } = useApi<DeptOverview[]>(["departments", days], `/api/departments?days=${days}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const maxC = Math.max(1, ...data.map((d) => d.concerns));
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Departments" title="Departments in your scope" subtitle={`Last ${days} days. Select a department for its full intelligence view.`} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data.map((d) => (
          <Link key={d.id} to={`/departments/${d.code}`} className="panel p-5 group hover:border-line-strong transition">
            <div className="flex items-start justify-between">
              <div><div className="font-display text-xl font-bold">{d.code}</div><div className="text-sm text-muted">{d.name}</div></div>
              <ArrowRight size={16} className="text-faint group-hover:text-lav" />
            </div>
            <div className="mt-4 flex items-end gap-1 h-10">
              <div className="w-full rounded-t-md bg-lav/25" style={{ height: `${Math.max(8, (d.concerns_prev / maxC) * 100)}%` }} title={`Previous period: ${d.concerns_prev}`} />
              <div className="w-full rounded-t-md bg-lav" style={{ height: `${Math.max(8, (d.concerns / maxC) * 100)}%` }} title={`This period: ${d.concerns}`} />
            </div>
            <div className="mt-1 flex justify-between text-2xs text-faint"><span>previous {d.concerns_prev}</span><span>now {d.concerns} concerns</span></div>
            <div className="mt-4 grid grid-cols-4 gap-2 border-t border-line pt-3 text-center">
              <div><div className="font-semibold tabular">{d.pending_queries}</div><div className="text-2xs text-faint">queries</div></div>
              <div><div className="font-semibold tabular">{d.open_issues}</div><div className="text-2xs text-faint">issues</div></div>
              <div><div className="font-semibold tabular">{d.signals}</div><div className="text-2xs text-faint">signals</div></div>
              <div><Trend value={d.concern_change} /><div className="text-2xs text-faint">change</div></div>
            </div>
          </Link>))}
      </div>
    </div>
  );
}

interface DeptDetail {
  department: { id: number; code: string; name: string; division: string | null }; overview: DeptOverview | null;
  categories: { category: string; label: string; value: number }[]; activity: Record<string, number | string>[];
  signals: Signal[]; issues: Issue[]; classes: Record<string, number | string>[];
  faculty_response: { name: string; queries: number; responded: number; open: number; median_response_h: number | null }[];
  queries: QuerySummary;
}

export function DepartmentDetail() {
  const { code } = useParams();
  const { days, setDrill } = useApp();
  const { data: me } = useMe();
  const listable = !!me?.nav.some((n) => n.key === "departments");
  const { data, isLoading, error } = useApi<DeptDetail>(["department", code, days], `/api/departments/${code}?days=${days}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const o = data.overview;
  return (
    <div className="space-y-5">
      <Link to={listable ? "/departments" : "/"} className="btn-ghost -ml-3 text-xs"><ArrowLeft size={14} />{listable ? "Departments" : "Overview"}</Link>
      <PageHeader eyebrow={data.department.division ?? "Department"} title={data.department.name} subtitle={`Department intelligence · last ${days} days`} />
      {o && <div className="panel p-5 grid grid-cols-2 md:grid-cols-5 gap-5">
        <Figure label="Messages" value={o.messages} />
        <Figure label="Student concerns" value={o.concerns} sub={<Trend value={o.concern_change} />} />
        <Figure label="Pending queries" value={o.pending_queries} sub={`${o.stale_queries} > 3 days`} tone="amber" />
        <Figure label="Open issues" value={o.open_issues} />
        <Figure label="Active signals" value={o.signals} sub={`${o.high_signals} high impact`} />
      </div>}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel eyebrow="Categories" title="What concerns are about">
          {data.categories.length ? <CategoryBars data={data.categories} height={Math.max(160, data.categories.length * 34)}
            onPick={(c, l) => setDrill({ title: `${code} · ${l}`, kind: "concerns", params: { category: c, department: code, days } })} /> : <Empty title="No concerns" />}
        </Panel>
        <Panel eyebrow="Activity" title="Weekly"><ActivityArea data={data.activity} keys={["messages", "concerns", "questions"]} /></Panel>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel eyebrow="Silent Signals" title="Recurring concerns">{data.signals.length ? data.signals.map((s) => <SignalRow key={s.id} s={s} />) : <Empty title="None" />}</Panel>
        <Panel eyebrow="Issues" title="Open issues">{data.issues.length ? data.issues.map((i) => <IssueLine key={i.id} i={i} />) : <Empty title="None" />}</Panel>
      </div>
      {data.faculty_response.length > 0 && (
        <Panel eyebrow="Faculty response patterns" title="Student query load">
          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">{data.faculty_response.map((f) => (
            <div key={f.name} className="rounded-xl border border-line p-3"><div className="font-medium text-sm">{f.name}</div>
              <div className="mt-1 text-xs text-muted">{f.open} open · {f.responded}/{f.queries} received a reply · median {f.median_response_h ?? "—"}h</div></div>))}</div>
          <div className="mt-3"><Note tone="amber">Descriptive only — never an indicator of performance.</Note></div>
        </Panel>)}
    </div>
  );
}
