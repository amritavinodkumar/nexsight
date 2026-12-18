import { useState } from "react";
import { Sparkles, Filter } from "lucide-react";
import { useApi, useApp } from "../lib/app";
import { qs } from "../lib/api";
import type { DeptOverview, QuerySummary } from "../lib/types";
import { ActivityArea, CategoryBars, HeatMatrix, IssueFlow, ResponseTrend } from "../components/charts";
import { ErrorState, PageHeader, PageSkeleton, Panel, Segmented, Badge } from "../components/ui";
import { DeptLanes } from "../components/widgets";

interface Analytics {
  personal: boolean; days: number; categories: { category: string; label: string; value: number }[];
  matrix: Record<string, number | string>[]; activity: Record<string, number | string>[];
  issue_flow: { week: string; opened: number; resolved: number; open_at_end: number }[]; queries: QuerySummary;
  departments: DeptOverview[]; available_departments: string[]; available_categories: { key: string; label: string }[];
  summary: string[];
}

export default function Pulse() {
  const { days, setDays, setDrill, askAssistant } = useApp();
  const [dept, setDept] = useState("");
  const [cat, setCat] = useState("");
  const { data, isLoading, error } = useApi<Analytics>(["analytics", days, dept, cat], `/api/analytics${qs({ days, department: dept, category: cat })}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const labels = Object.fromEntries(data.available_categories.map((c) => [c.key, c.label]));
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Institutional Pulse" title="Communication intelligence"
        subtitle="Every chart is computed from classified messages within your access scope. Select any bar, cell or point to inspect the underlying records."
        actions={<button className="btn-outline" onClick={() => askAssistant("What concerns are increasing?")}><Sparkles size={15} className="text-lav" />Explain trends</button>} />

      <div className="panel flex flex-wrap items-center gap-3 px-4 py-3 sticky top-0 z-10">
        <Filter size={15} className="text-faint" />
        <Segmented value={days} onChange={setDays} options={[{ value: 7, label: "7d" }, { value: 30, label: "30d" }, { value: 90, label: "90d" }]} />
        {data.available_departments.length > 1 && (
          <select className="input !w-auto !py-1.5" value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Department filter">
            <option value="">All departments in scope</option>{data.available_departments.map((d) => <option key={d}>{d}</option>)}
          </select>)}
        <select className="input !w-auto !py-1.5" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category filter">
          <option value="">All concern categories</option>{data.available_categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
        </select>
        {(dept || cat) && <button className="btn-ghost text-xs" onClick={() => { setDept(""); setCat(""); }}>Clear filters</button>}
        {data.personal && <Badge tone="azure">Your classes only</Badge>}
      </div>

      <section className="panel p-5 animate-rise">
        <div className="eyebrow flex items-center gap-2"><Sparkles size={12} className="text-lav" />Summary generated from the figures below</div>
        <ul className="mt-2 grid md:grid-cols-2 gap-x-8 gap-y-1.5">
          {data.summary.map((s, i) => <li key={i} className="text-sm text-muted leading-relaxed">• {s}</li>)}
        </ul>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-[1fr_1.3fr] gap-5">
        <Panel eyebrow="Category-wise" title="Concern categories">
          {data.categories.length ? <CategoryBars data={data.categories} height={Math.max(180, data.categories.length * 34)}
            onPick={(c, l) => setDrill({ title: l, kind: "concerns", params: { category: c, days, department: dept || undefined } })} />
            : <div className="py-10 text-center text-sm text-muted">No concern messages match these filters.</div>}
        </Panel>
        {!data.personal ? (
          <Panel eyebrow="Cross-department" title="Department × category">
            <HeatMatrix rows={data.matrix} categories={data.available_categories.map((c) => c.key)} labels={labels} />
          </Panel>) : (
          <Panel eyebrow="Response" title="Query response trend"><ResponseTrend data={data.queries.weekly} height={260} /></Panel>)}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Panel eyebrow="Weekly activity" title="Messages, concerns and student queries">
          <ActivityArea data={data.activity} keys={["messages", "concerns", "questions"]}
            onPick={(week) => setDrill({ title: `Concerns · week ending ${week}`, kind: "concerns", params: { week_end: week, days: 200, department: dept || undefined, category: cat || undefined } })} />
        </Panel>
        <Panel eyebrow="Pending vs resolved" title="Issue flow">
          <IssueFlow data={data.issue_flow} onPick={(status) => setDrill({ title: status ? "Resolved issues" : "Issues", kind: "issues", params: { status, department: dept || undefined } })} />
        </Panel>
      </div>

      {!data.personal && (
        <div className="grid grid-cols-1 xl:grid-cols-[1.4fr_1fr] gap-5">
          <Panel eyebrow="Comparison" title="Departments in your scope"><DeptLanes rows={data.departments.filter((d) => !dept || d.code === dept)} /></Panel>
          <Panel eyebrow="Student queries" title="Response trend"><ResponseTrend data={data.queries.weekly} />
            <p className="mt-2 text-2xs text-faint">Median hours to the first staff reply, among queries that received one. Descriptive only.</p></Panel>
        </div>)}
    </div>
  );
}
