import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Bell, CheckCheck, HelpCircle, Radar, KanbanSquare, ShieldAlert, AlarmClock, Settings2 } from "lucide-react";
import { useApi } from "../lib/app";
import { api } from "../lib/api";
import { Empty, ErrorState, PageHeader, PageSkeleton, Segmented } from "../components/ui";
import { ago } from "../lib/format";

interface N { id: number; kind: string; title: string; body: string | null; link: string | null; severity: string; created_at: string; read: boolean }
const ICON: Record<string, typeof Bell> = { query: HelpCircle, signal: Radar, issue: KanbanSquare, security: ShieldAlert, escalation: AlarmClock };

export default function Notifications() {
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const qc = useQueryClient();
  const { data, isLoading, error } = useApi<{ unread: number; items: N[] }>(["notifications", filter], `/api/notifications${filter === "unread" ? "?unread=true" : ""}`);
  const mark = useMutation({ mutationFn: (ids?: number[]) => api.post("/api/notifications/read", { ids: ids ?? null }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }) });
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const groups: Record<string, N[]> = {};
  for (const n of data.items) {
    const d = new Date(n.created_at); const t = new Date(); const diff = Math.floor((t.setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
    const g = diff <= 0 ? "Today" : diff === 1 ? "Yesterday" : diff < 7 ? "This week" : "Earlier";
    (groups[g] ??= []).push(n);
  }
  return (
    <div className="space-y-5 max-w-3xl">
      <PageHeader eyebrow="Notifications" title={data.unread ? `${data.unread} unread` : "You're all caught up"}
        actions={<><Link to="/settings" className="btn-ghost text-xs"><Settings2 size={14} />Preferences</Link>
          <button className="btn-outline text-xs" disabled={!data.unread || mark.isPending} onClick={() => mark.mutate(undefined)}><CheckCheck size={14} />Mark all read</button></>} />
      <Segmented value={filter} onChange={setFilter} options={[{ value: "all", label: "All" }, { value: "unread", label: "Unread" }]} />
      {!data.items.length ? <Empty icon={<Bell size={18} />} title="No notifications" /> : Object.entries(groups).map(([g, items]) => (
        <div key={g}>
          <div className="eyebrow mb-2">{g}</div>
          <div className="panel divide-y divide-line overflow-hidden">{items.map((n) => {
            const Icon = ICON[n.kind] ?? Bell;
            const inner = (
              <div className={clsx("flex gap-3 p-4 transition hover:bg-raised", !n.read && "bg-lav/[0.04]")}>
                <span className={clsx("grid h-9 w-9 shrink-0 place-items-center rounded-xl border",
                  n.severity === "high" ? "border-rose/35 bg-rose/12 text-rose" : n.severity === "medium" ? "border-amber/35 bg-amber/12 text-amber" : "border-line bg-raised text-muted")}><Icon size={16} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start gap-2"><span className={clsx("text-sm", !n.read ? "font-semibold" : "text-muted")}>{n.title}</span>
                    {!n.read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-lav" aria-label="unread" />}<span className="ml-auto whitespace-nowrap text-2xs text-faint">{ago(n.created_at)}</span></div>
                  {n.body && <p className="mt-0.5 text-xs text-muted line-clamp-2">{n.body}</p>}
                </div>
              </div>);
            return n.link ? <Link key={n.id} to={n.link} onClick={() => !n.read && mark.mutate([n.id])} className="block">{inner}</Link>
              : <button key={n.id} className="block w-full text-left" onClick={() => !n.read && mark.mutate([n.id])}>{inner}</button>;
          })}</div>
        </div>))}
    </div>
  );
}
