import { Link } from "react-router-dom";
import { useApi, type DrillSpec, useApp } from "../lib/app";
import { qs } from "../lib/api";
import type { Issue, MessageRef, QueryRow } from "../lib/types";
import { Restricted, Skeleton, StatusBadge, PriorityBadge, Badge } from "./ui";
import { ago, ageLabel, catColor } from "../lib/format";
import { MessageCard } from "./MessageCard";

export function DrillPanel({ spec }: { spec: DrillSpec }) {
  const { setDrill } = useApp();
  const { data, isLoading } = useApi<{ count: number; visible?: number; items: (MessageRef | QueryRow | Issue)[] }>(
    ["drill", spec], `/api/analytics/records${qs({ kind: spec.kind, ...spec.params })}`);
  if (isLoading || !data) return <div className="p-5 space-y-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-20" />)}</div>;
  return (
    <div className="p-5 space-y-3">
      <div className="text-xs text-muted">{data.count} record{data.count === 1 ? "" : "s"}
        {spec.kind === "concerns" && data.visible !== undefined && data.visible < data.count &&
          <> · {data.visible} readable by you; the rest are counted in aggregates only</>}</div>
      {spec.kind === "concerns" && (data.items as MessageRef[]).map((m) => <MessageCard key={m.id} m={m} />)}
      {spec.kind === "queries" && (data.items as QueryRow[]).map((q) => (
        <div key={q.id} className="rounded-xl border border-line p-3">
          <div className="flex items-center gap-2 text-xs text-muted"><StatusBadge status={q.status} /><span>{q.subject}</span><span className="ml-auto">{ageLabel(q.age_hours)}</span></div>
          {q.visible ? <p className="mt-2 text-sm">{q.text}</p> : <div className="mt-2"><Restricted>Question text restricted to authorised members.</Restricted></div>}
        </div>))}
      {spec.kind === "issues" && (data.items as Issue[]).map((i) => (
        <Link key={i.id} to={`/issues/${i.id}`} onClick={() => setDrill(null)} className="block rounded-xl border border-line p-3 hover:bg-raised">
          <div className="flex items-center gap-2"><span className="font-mono text-xs text-faint">{i.ref}</span><PriorityBadge priority={i.priority} /><StatusBadge status={i.status} /></div>
          <div className="mt-1.5 text-sm font-medium">{i.title}</div>
          <div className="mt-1 flex items-center gap-2 text-xs text-muted"><Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(i.category) }} />{i.category_label}</Badge>{i.department}<span className="ml-auto">{ago(i.created_at)}</span></div>
        </Link>))}
      {!data.items.length && <div className="text-sm text-muted">No records.</div>}
    </div>
  );
}
