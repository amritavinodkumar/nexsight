import { useState } from "react";
import clsx from "clsx";
import { FileText, FileDown, Table2, Calendar, Lock } from "lucide-react";
import { useApi } from "../lib/app";
import { qs } from "../lib/api";
import { Empty, ErrorState, Field, Note, PageHeader, PageSkeleton, Skeleton, DemoBadge } from "../components/ui";
import { dateTime } from "../lib/format";

interface Kinds { kinds: { kind: string; title: string; default_days: number }[]; can_export: boolean; departments: string[] }
interface Report { kind: string; title: string; days: number; generated_at: string; generated_for: string; scope: string; data_label: string;
  sections: { heading: string; paragraphs: string[]; table: { columns: string[]; rows: (string | number)[][] } | null }[] }

const DESCR: Record<string, string> = {
  daily: "Today's queries, concerns and open work in your scope.",
  weekly_department: "Department activity, concern categories and issue progress for the week.",
  monthly_institution: "Institution- or division-wide comparison across departments.",
  unresolved_issues: "Every open issue with age, priority and escalation level.",
  student_queries: "Student query status, answer states and response-time context.",
  emerging_concerns: "Silent Signals that are new or rising, with evidence counts.",
  security: "Potential incidents awaiting or after human verification (restricted).",
};

export default function Reports() {
  const k = useApi<Kinds>(["report-kinds"], "/api/reports");
  const [kind, setKind] = useState<string | null>(null);
  const [days, setDays] = useState<number | "">("");
  const [dept, setDept] = useState("");
  const active = kind ?? k.data?.kinds[0]?.kind ?? null;
  const params = { days: days || undefined, department: dept || undefined };
  const rep = useApi<Report>(["report", active, days, dept], active ? `/api/reports/${active}${qs(params)}` : null);
  if (k.isLoading) return <PageSkeleton />;
  if (k.error || !k.data) return <ErrorState error={k.error} />;
  if (!k.data.kinds.length) return <Empty title="No reports available for your role" />;
  const href = (format: string) => `/api/reports/${active}${qs({ ...params, format })}`;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Reports" title="Generate & export" subtitle="Reports are built from the same permission-scoped records you see in NexSight. Exports are audited." />
      <div className="grid grid-cols-1 xl:grid-cols-[300px_1fr] gap-5">
        <div className="space-y-2">
          {k.data.kinds.map((x) => (
            <button key={x.kind} onClick={() => setKind(x.kind)} className={clsx("w-full text-left panel p-3.5 transition",
              active === x.kind ? "border-lav/60 bg-lav/8" : "hover:border-line-strong")}>
              <div className="flex items-center gap-2 font-medium text-sm">{x.kind === "security" ? <Lock size={14} className="text-rose" /> : <FileText size={14} className="text-lav" />}{x.title}</div>
              <div className="mt-1 text-xs text-muted">{DESCR[x.kind]}</div>
              <div className="mt-1.5 text-2xs text-faint inline-flex items-center gap-1"><Calendar size={10} />default {x.default_days} day(s)</div>
            </button>))}
        </div>
        <div className="space-y-4 min-w-0">
          <div className="panel p-4 flex flex-wrap items-end gap-3">
            <Field label="Period"><select className="input w-40" value={days} onChange={(e) => setDays(e.target.value ? Number(e.target.value) : "")}>
              <option value="">Report default</option>{[1, 7, 14, 30, 90, 180].map((d) => <option key={d} value={d}>Last {d} day{d > 1 ? "s" : ""}</option>)}</select></Field>
            {k.data.departments.length > 1 && <Field label="Department"><select className="input w-40" value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="">All in scope</option>{k.data.departments.map((d) => <option key={d}>{d}</option>)}</select></Field>}
            <div className="ml-auto flex gap-2">
              {k.data.can_export ? (<>
                <a className="btn-outline" href={href("csv")} download><Table2 size={15} />CSV</a>
                <a className="btn-primary" href={href("pdf")} download><FileDown size={15} />PDF</a>
              </>) : <span className="text-xs text-muted">Export requires the <code>export_data</code> capability.</span>}
            </div>
          </div>
          {rep.isLoading ? <Skeleton className="h-96" /> : rep.error || !rep.data ? <ErrorState error={rep.error} /> : (
            <article className="panel p-6 md:p-8">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
                <div><div className="eyebrow">NexSight report · {rep.data.scope}</div><h2 className="mt-1 font-display text-2xl font-bold">{rep.data.title}</h2>
                  <div className="mt-1 text-xs text-muted">Last {rep.data.days} day(s) · prepared for {rep.data.generated_for} · {dateTime(rep.data.generated_at)}</div></div>
                {rep.data.data_label.startsWith("DEMO") ? <DemoBadge /> : <span className="chip bg-mint/12 text-mint">{rep.data.data_label}</span>}
              </div>
              {rep.data.sections.map((s) => (
                <section key={s.heading} className="mt-6">
                  <h3 className="font-semibold">{s.heading}</h3>
                  {s.paragraphs.map((p, i) => <p key={i} className="mt-1.5 text-sm text-muted">{p}</p>)}
                  {s.table && (s.table.rows.length ? (
                    <div className="mt-3 overflow-x-auto rounded-xl border border-line">
                      <table className="w-full text-sm"><thead className="bg-raised text-left text-2xs uppercase tracking-wider text-faint">
                        <tr>{s.table.columns.map((c) => <th key={c} className="px-3 py-2 font-semibold whitespace-nowrap">{c}</th>)}</tr></thead>
                        <tbody>{s.table.rows.map((r, i) => <tr key={i} className="border-t border-line/70">{r.map((c, j) => <td key={j} className={clsx("px-3 py-2 align-top", j === 0 && "font-medium", typeof c === "number" && "tabular")}>{String(c)}</td>)}</tr>)}</tbody></table>
                    </div>) : <p className="mt-2 text-xs text-faint">No records.</p>)}
                </section>))}
              <div className="mt-6"><Note>Figures are computed from stored records at generation time. AI-detected patterns are labelled as such and are not verified incidents unless stated.</Note></div>
            </article>)}
        </div>
      </div>
    </div>
  );
}
