import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowLeft, Plus, List, Columns3, MessageSquare, UserPlus, Flag, Bell, Sparkles, CircleDot, Radar } from "lucide-react";
import { useApi, useMe } from "../lib/app";
import { api, qs } from "../lib/api";
import type { Issue, MessageRef } from "../lib/types";
import { Badge, Empty, ErrorState, Field, KV, Modal, Note, PageHeader, PageSkeleton, Panel, PriorityBadge, Segmented, StatusBadge, statusLabel } from "../components/ui";
import { MessageCard } from "../components/MessageCard";
import { ago, catColor, date, dateTime } from "../lib/format";

const FLOW = ["new", "awaiting_verification", "verified", "assigned", "in_progress", "resolved", "closed"];
const OPEN = FLOW.slice(0, 5).join(",");

export function IssueList() {
  const [status, setStatus] = useState(OPEN);
  const [view, setView] = useState<"list" | "board">("list");
  const [mine, setMine] = useState(false);
  const [creating, setCreating] = useState(false);
  const { data, isLoading, error } = useApi<{ items: Issue[]; can_create: boolean; can_assign: boolean }>(
    ["issues", status, mine], `/api/issues${qs({ status, mine })}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Accountability" title="Issue management"
        subtitle="Every issue carries its evidence, owner and a full timeline. AI-proposed issues start as “Newly identified” and need human verification."
        actions={data.can_create && <button className="btn-primary" onClick={() => setCreating(true)}><Plus size={15} />New issue</button>} />
      <div className="flex flex-wrap items-center gap-2">
        <Segmented value={status} onChange={setStatus} options={[{ value: OPEN, label: "Open" }, { value: "new,awaiting_verification", label: "Needs verification" },
          { value: "assigned,in_progress", label: "In progress" }, { value: "resolved,closed", label: "Resolved" }, { value: "", label: "All" }]} />
        <Segmented value={mine ? "mine" : "all"} onChange={(v) => setMine(v === "mine")} options={[{ value: "all", label: "In my scope" }, { value: "mine", label: "Assigned to me" }]} />
        <div className="ml-auto"><Segmented value={view} onChange={setView} options={[{ value: "list", label: <List size={14} /> }, { value: "board", label: <Columns3 size={14} /> }]} /></div>
      </div>
      {!data.items.length ? <Empty title="No issues in this view" /> : view === "list" ? (
        <div className="panel overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-raised/60 text-left"><tr className="eyebrow">
              <th className="px-4 py-2.5 font-semibold">Issue</th><th className="px-3 font-semibold hidden md:table-cell">Department</th>
              <th className="px-3 font-semibold">Priority</th><th className="px-3 font-semibold">Status</th>
              <th className="px-3 font-semibold hidden lg:table-cell">Owner</th><th className="px-3 font-semibold hidden lg:table-cell text-right">Updated</th></tr></thead>
            <tbody>{data.items.map((i) => (
              <tr key={i.id} className="border-t border-line/70 hover:bg-raised/50">
                <td className="px-4 py-3"><Link to={`/issues/${i.id}`} className="block">
                  <div className="flex items-center gap-2"><span className="font-mono text-xs text-faint">{i.ref}</span>
                    {i.source !== "manual" && <Badge tone="lav" icon={i.source === "signal" ? <Radar size={10} /> : <Sparkles size={10} />}>{i.source === "ai" ? "AI-proposed" : "From signal"}</Badge>}
                    {i.overdue && <Badge tone="rose">Past due</Badge>}</div>
                  <div className="mt-1 font-medium hover:text-lav">{i.title}</div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-xs text-muted"><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(i.category) }} />{i.category_label}</div></Link></td>
                <td className="px-3 hidden md:table-cell">{i.department ?? "—"}</td>
                <td className="px-3"><PriorityBadge priority={i.priority} /></td>
                <td className="px-3"><StatusBadge status={i.status} /></td>
                <td className="px-3 hidden lg:table-cell text-muted">{i.assignee ?? <span className="text-amber">Unassigned</span>}</td>
                <td className="px-3 hidden lg:table-cell text-right text-xs text-faint">{ago(i.updated_at)}</td>
              </tr>))}</tbody>
          </table>
        </div>) : (
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-7 overflow-x-auto">
          {FLOW.map((st) => {
            const col = data.items.filter((i) => i.status === st);
            return (
              <div key={st} className="rounded-2xl border border-line bg-sunken/50 p-2.5 min-h-[160px] min-w-[180px]">
                <div className="flex items-center justify-between px-1 mb-2"><StatusBadge status={st} /><span className="text-xs text-faint">{col.length}</span></div>
                <div className="space-y-2">{col.map((i) => (
                  <Link to={`/issues/${i.id}`} key={i.id} className="block rounded-xl border border-line bg-surface p-2.5 hover:border-line-strong">
                    <div className="flex items-center justify-between"><span className="font-mono text-2xs text-faint">{i.ref}</span><PriorityBadge priority={i.priority} /></div>
                    <div className="mt-1.5 text-xs font-medium leading-snug">{i.title}</div>
                    <div className="mt-1.5 text-2xs text-muted">{i.assignee ?? "Unassigned"}</div>
                  </Link>))}</div>
              </div>);
          })}
        </div>)}
      <CreateIssue open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}

function CreateIssue({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: me } = useMe();
  const nav = useNavigate();
  const qc = useQueryClient();
  const leader = !!me && ["institution", "division", "department"].includes(me.scope.insight_scope);
  const deptList = useApi<{ id: number; code: string }[]>(["dept-list"], open && leader ? "/api/departments" : null);
  const [f, setF] = useState({ title: "", description: "", category: "infrastructure", priority: "medium", department_id: "" });
  const deps = deptList.data ?? me?.departments ?? [];
  const create = useMutation({
    mutationFn: () => api.post<{ id: number }>("/api/issues", { ...f, department_id: f.department_id ? Number(f.department_id) : null }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["issues"] }); onClose(); nav(`/issues/${r.id}`); },
  });
  return (
    <Modal open={open} onClose={onClose} title="New issue" footer={<>
      <button className="btn-ghost" onClick={onClose}>Cancel</button>
      <button className="btn-primary" disabled={f.title.length < 4 || create.isPending} onClick={() => create.mutate()}>Create issue</button></>}>
      <Field label="Title"><input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} autoFocus /></Field>
      <Field label="Description"><textarea className="input min-h-[90px]" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
      <div className="grid grid-cols-3 gap-3">
        <Field label="Category"><select className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>
          {["academic_question", "examination", "assignment", "timetable", "faculty_concern", "student_welfare", "infrastructure", "administrative", "communication_gap"].map((c) => <option key={c} value={c}>{statusLabel(c)}</option>)}</select></Field>
        <Field label="Priority"><select className="input" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}>
          {["low", "medium", "high", "critical"].map((p) => <option key={p}>{p}</option>)}</select></Field>
        <Field label="Department"><select className="input" value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}>
          <option value="">—</option>{deps.map((d) => <option key={d.id} value={d.id}>{d.code}</option>)}</select></Field>
      </div>
      {create.error && <p className="text-sm text-rose">{(create.error as Error).message}</p>}
    </Modal>
  );
}

interface IssueDetailT extends Issue {
  events: { id: number; at: string; kind: string; from: string | null; to: string | null; note: string | null; actor: string }[];
  evidence: MessageRef[]; signal_id: number | null; can_edit: boolean; can_assign: boolean;
  assignable: { id: number; name: string; title: string }[]; created_by: string;
}

const EVENT_ICON: Record<string, typeof CircleDot> = { created: Sparkles, status: CircleDot, assign: UserPlus, comment: MessageSquare, priority: Flag, escalation: Bell };

export function IssueDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const { data: i, isLoading, error } = useApi<IssueDetailT>(["issue", id], `/api/issues/${id}`);
  const [comment, setComment] = useState("");
  const [notes, setNotes] = useState("");
  const upd = useMutation({ mutationFn: (b: Record<string, unknown>) => api.patch(`/api/issues/${id}`, b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["issue", id] }); qc.invalidateQueries({ queryKey: ["issues"] }); setComment(""); } });
  if (isLoading) return <PageSkeleton />;
  if (error || !i) return <ErrorState error={error} />;
  const idx = FLOW.indexOf(i.status);
  const next = FLOW.slice(idx + 1, idx + 3);
  return (
    <div className="space-y-5">
      <Link to="/issues" className="btn-ghost -ml-3 text-xs"><ArrowLeft size={14} />Issues</Link>
      <PageHeader eyebrow={<span className="font-mono">{i.ref} · {i.category_label} · {i.department ?? "Institution"}</span>} title={i.title}
        actions={<><PriorityBadge priority={i.priority} /><StatusBadge status={i.status} /></>} />
      {/* status rail */}
      <div className="panel p-4 overflow-x-auto">
        <ol className="flex min-w-[720px] items-center">
          {FLOW.map((st, k) => (
            <li key={st} className="flex flex-1 items-center">
              <div className="flex flex-col items-center gap-1.5 min-w-[90px]">
                <span className={clsx("grid h-7 w-7 place-items-center rounded-full border-2 text-2xs font-bold",
                  k < idx ? "border-mint bg-mint/15 text-mint" : k === idx ? "border-lav bg-lav text-white dark:text-[#120d2e]" : "border-line text-faint")}>{k + 1}</span>
                <span className={clsx("text-2xs text-center", k === idx ? "text-ink font-semibold" : "text-faint")}>{statusLabel(st)}</span>
              </div>
              {k < FLOW.length - 1 && <span className={clsx("h-0.5 flex-1 rounded", k < idx ? "bg-mint/60" : "bg-line")} />}
            </li>))}
        </ol>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-[1.5fr_1fr] gap-5">
        <div className="space-y-5 min-w-0">
          <Panel eyebrow="Description" title="What is happening">
            <p className="whitespace-pre-line text-sm leading-relaxed text-muted">{i.description}</p>
            {i.signal_id && <Link to={`/signals/${i.signal_id}`} className="mt-3 inline-flex items-center gap-1.5 text-sm text-lav hover:underline"><Radar size={14} />View originating Silent Signal</Link>}
            {i.resolution_notes && <div className="mt-4 rounded-xl border border-mint/30 bg-mint/8 p-3 text-sm"><div className="eyebrow !text-mint mb-1">Resolution notes</div>{i.resolution_notes}</div>}
          </Panel>
          <Panel eyebrow="Timeline" title="Activity">
            <ol className="relative border-l border-line ml-2">
              {i.events.map((e) => {
                const Icon = EVENT_ICON[e.kind] ?? CircleDot;
                return (
                  <li key={e.id} className="ml-5 pb-4 last:pb-0">
                    <span className="absolute -left-[11px] grid h-[22px] w-[22px] place-items-center rounded-full border border-line bg-surface text-muted"><Icon size={11} /></span>
                    <div className="text-sm"><b className="text-ink">{e.actor}</b> <span className="text-muted">{
                      e.kind === "created" ? "created the issue" : e.kind === "status" ? <>moved it from <b>{statusLabel(e.from ?? "")}</b> to <b>{statusLabel(e.to ?? "")}</b></> :
                      e.kind === "assign" ? <>assigned it to <b>{e.to}</b></> : e.kind === "priority" ? <>changed priority to <b>{e.to}</b></> :
                      e.kind === "escalation" ? <>sent an automatic escalation ({e.to})</> : "commented"}</span></div>
                    {e.note && <p className="mt-1 rounded-lg bg-raised px-3 py-2 text-sm text-muted">{e.note}</p>}
                    <div className="mt-0.5 text-2xs text-faint">{dateTime(e.at)}</div>
                  </li>);
              })}
            </ol>
            {i.can_edit && (
              <div className="mt-4 flex gap-2">
                <input className="input" placeholder="Add a comment…" value={comment} onChange={(e) => setComment(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && comment && upd.mutate({ comment })} aria-label="Comment" />
                <button className="btn-outline" disabled={!comment || upd.isPending} onClick={() => upd.mutate({ comment })}>Post</button>
              </div>)}
          </Panel>
          <Panel eyebrow={`Supporting conversation references · ${i.evidence.length}`} title="Evidence">
            {i.evidence.length ? <div className="space-y-2">{i.evidence.map((m) => <MessageCard key={m.id} m={m} compact />)}</div> : <p className="text-sm text-muted">No linked messages.</p>}
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel eyebrow="Details" title="Ownership">
            <KV k="Assigned to" v={i.assignee ?? <span className="text-amber">Unassigned</span>} />
            <KV k="Created by" v={i.created_by} />
            <KV k="Source" v={i.source === "ai" ? "AI-proposed" : i.source === "signal" ? "Silent Signal" : "Manual"} />
            <KV k="Created" v={date(i.created_at)} />
            <KV k="Due" v={i.due_at ? <span className={i.overdue ? "text-rose" : ""}>{date(i.due_at)}</span> : "—"} />
            <KV k="Escalation level" v={i.escalation_level} />
          </Panel>
          {i.can_edit ? (
            <Panel eyebrow="Actions" title="Update issue">
              <div className="space-y-4">
                {i.can_assign && (
                  <Field label="Assign to (people responsible for this department)">
                    <select className="input" value={i.assignee_id ?? ""} onChange={(e) => e.target.value && upd.mutate({ assignee_user_id: Number(e.target.value) })}>
                      <option value="">Choose…</option>{i.assignable.map((u) => <option key={u.id} value={u.id}>{u.name} — {u.title}</option>)}
                    </select></Field>)}
                <Field label="Priority"><select className="input" value={i.priority} onChange={(e) => upd.mutate({ priority: e.target.value })}>
                  {["low", "medium", "high", "critical"].map((p) => <option key={p}>{p}</option>)}</select></Field>
                {next.includes("resolved") || i.status === "resolved" ? (
                  <Field label="Resolution notes (required to resolve)"><textarea className="input min-h-[70px]" value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>) : null}
                <div className="flex flex-wrap gap-2">
                  {next.map((st) => (
                    <button key={st} className="btn-outline text-xs" disabled={upd.isPending || (["resolved", "closed"].includes(st) && !notes && !i.resolution_notes)}
                      onClick={() => upd.mutate({ status: st, resolution_notes: notes || undefined })}>Move to {statusLabel(st)}</button>))}
                  {["resolved", "closed"].includes(i.status) && <button className="btn-ghost text-xs" onClick={() => upd.mutate({ status: "in_progress" })}>Reopen</button>}
                </div>
                {upd.error && <p className="text-sm text-rose">{(upd.error as Error).message}</p>}
              </div>
            </Panel>) : <Note>You can view this issue but your role can't change it.</Note>}
          <Note>Escalation reminders are sent automatically when an issue passes its due date or SLA without movement: first to the owner and department head, then to division or institution leadership.</Note>
        </div>
      </div>
    </div>
  );
}
