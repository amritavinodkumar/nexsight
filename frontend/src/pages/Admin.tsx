import { useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Users, Network, KeyRound, Database, ScrollText, Archive, RefreshCw, Plus, Trash2, AlertTriangle, CheckCircle2, Search, RotateCcw } from "lucide-react";
import { useApi, useMe } from "../lib/app";
import { api, qs } from "../lib/api";
import { Badge, DemoBadge, Empty, ErrorState, Field, Modal, Note, PageHeader, PageSkeleton, Panel, StatusBadge } from "../components/ui";
import { ago, dateTime } from "../lib/format";

interface Role { id: number; key: string; name: string; scope_level: string; rank: number; capabilities: string[]; entra_app_role: string | null; description: string | null; is_system: boolean }
interface Meta { roles: Role[]; capabilities: Record<string, string>; departments: { id: number; code: string; name: string; division_id: number | null }[];
  divisions: { id: number; code: string; name: string }[]; microsoft_configured: boolean; can: Record<string, boolean> }

const useMeta = () => useApi<Meta>(["admin-meta"], "/api/admin/meta");

export default function Admin() {
  const meta = useMeta();
  if (meta.isLoading) return <PageSkeleton />;
  if (meta.error || !meta.data) return <ErrorState error={meta.error} />;
  const c = meta.data.can;
  const tabs = [
    c.admin_identity && { to: "users", label: "Users & roles", icon: Users },
    c.admin_identity && { to: "groups", label: "Group mappings", icon: Network },
    c.admin_identity && { to: "roles", label: "Roles & capabilities", icon: KeyRound },
    c.admin_sources && { to: "sources", label: "Data sources", icon: Database },
    c.view_audit && { to: "audit", label: "Audit log", icon: ScrollText },
    c.manage_retention && { to: "retention", label: "Retention", icon: Archive },
  ].filter(Boolean) as { to: string; label: string; icon: typeof Users }[];
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Administration" title="Identity, data & governance"
        subtitle={meta.data.microsoft_configured ? "Microsoft Entra ID is configured." : "Microsoft Entra ID is not configured — running on demonstration identities only."} />
      <nav className="flex gap-1 overflow-x-auto border-b border-line" aria-label="Administration sections">
        {tabs.map((t) => (
          <NavLink key={t.to} to={`/admin/${t.to}`} className={({ isActive }) => clsx("inline-flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm transition -mb-px",
            isActive ? "border-lav text-ink font-medium" : "border-transparent text-muted hover:text-ink")}><t.icon size={15} />{t.label}</NavLink>))}
      </nav>
      <Routes>
        <Route index element={<Navigate to={tabs[0]?.to ?? "audit"} replace />} />
        {c.admin_identity && <Route path="users" element={<UsersTab meta={meta.data} />} />}
        {c.admin_identity && <Route path="groups" element={<GroupsTab meta={meta.data} />} />}
        {c.admin_identity && <Route path="roles" element={<RolesTab meta={meta.data} />} />}
        {c.admin_sources && <Route path="sources" element={<SourcesTab meta={meta.data} />} />}
        {c.view_audit && <Route path="audit" element={<AuditTab />} />}
        {c.manage_retention && <Route path="retention" element={<RetentionTab />} />}
        <Route path="*" element={<Empty title="Not available for your role" />} />
      </Routes>
    </div>
  );
}

/* ------------------------------------------------------------------ users */
interface AUser { id: number; name: string; email: string; title: string | null; is_demo: boolean; is_active: boolean; mapping_verified: boolean; last_login_at: string | null;
  entra_groups: number; roles: { id: number; key: string; name: string; source: string }[]; departments: { id: number; code: string; relation: string; source: string }[];
  divisions: { id: number; name: string; source: string }[] }

const srcTone = (s: string) => (s === "admin" ? "amber" : "azure") as "amber" | "azure";
const srcLabel = (s: string) => ({ entra_app_role: "app role", entra_group: "group", demo: "demo claim", admin: "admin" }[s] ?? s);

function UsersTab({ meta }: { meta: Meta }) {
  const [q, setQ] = useState(""); const [unv, setUnv] = useState(false);
  const [edit, setEdit] = useState<AUser | null>(null);
  const { data, isLoading, error } = useApi<AUser[]>(["admin-users", q, unv], `/api/admin/users${qs({ q: q || undefined, unverified: unv || undefined })}`);
  return (
    <div className="space-y-4">
      <Note>Roles from Entra app roles and group mappings are rebuilt at every sign-in and cannot be removed here — change them in Microsoft Entra. Administrator assignments add to them and are audited.</Note>
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" /><input className="input pl-8 w-72" placeholder="Search staff" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={unv} onChange={(e) => setUnv(e.target.checked)} />Needs verification</label>
      </div>
      {isLoading ? <PageSkeleton /> : error || !data ? <ErrorState error={error} /> : (
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm"><thead className="text-left text-2xs uppercase tracking-wider text-faint"><tr className="border-b border-line">
            <th className="px-4 py-2.5">Person</th><th className="px-4">Roles</th><th className="px-4">Scope</th><th className="px-4">Status</th><th className="px-4">Last sign-in</th><th /></tr></thead>
            <tbody>{data.map((u) => (
              <tr key={u.id} className="border-b border-line/60 last:border-0 hover:bg-raised/60">
                <td className="px-4 py-3"><div className="font-medium">{u.name}{u.is_demo && <DemoBadge className="ml-2" />}</div><div className="text-xs text-muted">{u.email}{u.title ? ` · ${u.title}` : ""}</div></td>
                <td className="px-4"><div className="flex flex-wrap gap-1">{u.roles.map((r) => <Badge key={r.key + r.source} tone={srcTone(r.source)}>{r.name} · {srcLabel(r.source)}</Badge>)}{!u.roles.length && <span className="text-xs text-rose">none</span>}</div></td>
                <td className="px-4 text-xs text-muted">{[...u.departments.map((d) => `${d.code}·${d.relation}`), ...u.divisions.map((d) => d.name)].join(", ") || "—"}</td>
                <td className="px-4">{!u.is_active ? <Badge tone="rose">inactive</Badge> : u.mapping_verified ? <Badge tone="mint">verified</Badge> : <Badge tone="amber">unverified</Badge>}</td>
                <td className="px-4 text-xs text-muted whitespace-nowrap">{u.last_login_at ? ago(u.last_login_at) : "never"}</td>
                <td className="px-4 text-right"><button className="btn-ghost text-xs" onClick={() => setEdit(u)}>Edit</button></td>
              </tr>))}</tbody></table>
          {!data.length && <Empty title="No matching staff" />}
        </div>)}
      {edit && <EditUser u={edit} meta={meta} onClose={() => setEdit(null)} />}
    </div>
  );
}

function EditUser({ u, meta, onClose }: { u: AUser; meta: Meta; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const [roles, setRoles] = useState<number[]>(u.roles.filter((r) => r.source === "admin").map((r) => r.id));
  const [deps, setDeps] = useState<{ department_id: number; relation: string }[]>(u.departments.filter((d) => d.source === "admin").map((d) => ({ department_id: d.id, relation: d.relation })));
  const [divs, setDivs] = useState<number[]>(u.divisions.filter((d) => d.source === "admin").map((d) => d.id));
  const [verified, setVerified] = useState(u.mapping_verified); const [active, setActive] = useState(u.is_active);
  const save = useMutation({ mutationFn: () => api.put(`/api/admin/users/${u.id}`, { role_ids: roles, departments: deps, division_ids: divs, verified, is_active: active }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-users"] }); onClose(); } });
  const external = u.roles.filter((r) => r.source !== "admin");
  return (
    <Modal open onClose={onClose} title={`Assignments · ${u.name}`} footer={<>
      {save.error && <span className="mr-auto text-xs text-rose">{(save.error as Error).message}</span>}
      <button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={save.isPending} onClick={() => save.mutate()}>Save & audit</button></>}>
      <div className="space-y-4">
        {external.length > 0 && <div><div className="eyebrow mb-1.5">From Microsoft Entra (read-only)</div><div className="flex flex-wrap gap-1">{external.map((r) => <Badge key={r.key} tone="azure">{r.name} · {srcLabel(r.source)}</Badge>)}</div></div>}
        <div><div className="eyebrow mb-1.5">Administrator-assigned roles</div><div className="grid grid-cols-2 gap-1.5">{meta.roles.map((r) => (
          <label key={r.id} className="flex items-center gap-2 rounded-lg border border-line px-2.5 py-1.5 text-sm"><input type="checkbox" checked={roles.includes(r.id)}
            onChange={(e) => setRoles(e.target.checked ? [...roles, r.id] : roles.filter((x) => x !== r.id))} />{r.name}</label>))}</div></div>
        <div><div className="eyebrow mb-1.5">Department responsibilities</div>
          {deps.map((d, i) => (
            <div key={i} className="mb-1.5 flex gap-2">
              <select className="input" value={d.department_id} onChange={(e) => setDeps(deps.map((x, j) => (j === i ? { ...x, department_id: Number(e.target.value) } : x)))}>{meta.departments.map((x) => <option key={x.id} value={x.id}>{x.code} — {x.name}</option>)}</select>
              <select className="input w-40" value={d.relation} onChange={(e) => setDeps(deps.map((x, j) => (j === i ? { ...x, relation: e.target.value } : x)))}>{["member", "head", "coordinator", "welfare"].map((r) => <option key={r}>{r}</option>)}</select>
              <button className="btn-ghost !px-2" aria-label="Remove" onClick={() => setDeps(deps.filter((_, j) => j !== i))}><Trash2 size={14} /></button>
            </div>))}
          <button className="btn-ghost text-xs" onClick={() => setDeps([...deps, { department_id: meta.departments[0].id, relation: "member" }])}><Plus size={13} />Add department</button></div>
        <div><div className="eyebrow mb-1.5">Divisions</div><div className="flex flex-wrap gap-2">{meta.divisions.map((d) => (
          <label key={d.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={divs.includes(d.id)} onChange={(e) => setDivs(e.target.checked ? [...divs, d.id] : divs.filter((x) => x !== d.id))} />{d.name}</label>))}</div></div>
        <div className="flex gap-6 border-t border-line pt-3">
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} />Identity mapping verified</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={active} disabled={me?.user.id === u.id} onChange={(e) => setActive(e.target.checked)} />Active</label>
        </div>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ group mappings */
interface GM { id: number; entra_group_id: string; group_name: string; role: string; role_id: number; department: string | null; division: string | null; relation: string }
function GroupsTab({ meta }: { meta: Meta }) {
  const qc = useQueryClient();
  const { data, isLoading, error } = useApi<GM[]>(["admin-groups"], "/api/admin/group-mappings");
  const [f, setF] = useState({ entra_group_id: "", group_name: "", role_id: meta.roles[0]?.id ?? 0, department_id: "", division_id: "", relation: "member" });
  const add = useMutation({ mutationFn: () => api.post("/api/admin/group-mappings", { ...f, department_id: f.department_id ? Number(f.department_id) : null, division_id: f.division_id ? Number(f.division_id) : null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-groups"] }); setF({ ...f, entra_group_id: "", group_name: "" }); } });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/api/admin/group-mappings/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-groups"] }) });
  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
      <Panel eyebrow="Entra security groups" title="Group → role & scope mappings" pad={false}>
        {isLoading ? <div className="p-5"><PageSkeleton /></div> : error || !data ? <ErrorState error={error} /> : data.length ? (
          <div className="divide-y divide-line">{data.map((g) => (
            <div key={g.id} className="flex items-center gap-3 px-5 py-3">
              <div className="min-w-0 flex-1"><div className="font-medium text-sm">{g.group_name}</div><div className="font-mono text-2xs text-faint truncate">{g.entra_group_id}</div></div>
              <Badge tone="lav">{g.role}</Badge><span className="text-xs text-muted w-36">{g.department ?? g.division ?? "—"} · {g.relation}</span>
              <button className="btn-ghost !px-2" aria-label="Delete mapping" onClick={() => confirm(`Remove mapping for ${g.group_name}?`) && del.mutate(g.id)}><Trash2 size={14} /></button>
            </div>))}</div>) : <Empty title="No group mappings yet" />}
      </Panel>
      <Panel eyebrow="Add" title="New mapping">
        <div className="space-y-3">
          <Field label="Entra group object ID" hint="From Entra admin center → Groups → Object ID"><input className="input font-mono text-xs" value={f.entra_group_id} onChange={(e) => setF({ ...f, entra_group_id: e.target.value.trim() })} placeholder="00000000-0000-0000-0000-000000000000" /></Field>
          <Field label="Display name"><input className="input" value={f.group_name} onChange={(e) => setF({ ...f, group_name: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={f.role_id} onChange={(e) => setF({ ...f, role_id: Number(e.target.value) })}>{meta.roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Department"><select className="input" value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}><option value="">—</option>{meta.departments.map((d) => <option key={d.id} value={d.id}>{d.code}</option>)}</select></Field>
            <Field label="Relation"><select className="input" value={f.relation} onChange={(e) => setF({ ...f, relation: e.target.value })}>{["member", "head", "coordinator", "welfare"].map((r) => <option key={r}>{r}</option>)}</select></Field>
          </div>
          <Field label="Division"><select className="input" value={f.division_id} onChange={(e) => setF({ ...f, division_id: e.target.value })}><option value="">—</option>{meta.divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
          {add.error && <p className="text-xs text-rose">{(add.error as Error).message}</p>}
          <button className="btn-primary w-full" disabled={!/^[0-9a-fA-F-]{36}$/.test(f.entra_group_id) || !f.group_name || add.isPending} onClick={() => add.mutate()}><Plus size={14} />Add mapping</button>
          <p className="text-2xs text-faint">Requires the <code>groups</code> claim in the ID token (configure under Token configuration). Users in more than 150/200 groups receive an overage claim; NexSight then reads memberships through Graph.</p>
        </div>
      </Panel>
    </div>
  );
}

/* ------------------------------------------------------------------ roles */
function RolesTab({ meta }: { meta: Meta }) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Record<number, string[]>>({});
  const save = useMutation({ mutationFn: (r: Role) => api.put(`/api/admin/roles/${r.id}`, { capabilities: draft[r.id] ?? r.capabilities, scope_level: r.scope_level, entra_app_role: r.entra_app_role }),
    onSuccess: (_, r) => { qc.invalidateQueries({ queryKey: ["admin-meta"] }); setDraft((d) => { const n = { ...d }; delete n[r.id]; return n; }); } });
  const caps = Object.keys(meta.capabilities);
  return (
    <div className="space-y-4">
      <Note tone="amber">Capability changes take effect at each user's next request and are audited. Role scope (institution / division / department / self) still limits what any capability can reach.</Note>
      {save.error && <p className="text-sm text-rose">{(save.error as Error).message}</p>}
      <div className="panel overflow-x-auto">
        <table className="text-xs"><thead><tr className="border-b border-line">
          <th className="sticky left-0 bg-surface px-3 py-2 text-left font-semibold text-faint uppercase tracking-wider text-2xs">Capability</th>
          {meta.roles.map((r) => <th key={r.id} className="px-2 py-2 text-center align-bottom"><div className="font-semibold text-ink">{r.name}</div><div className="font-mono text-2xs text-faint">{r.entra_app_role}</div><div className="text-2xs text-muted">{r.scope_level}</div></th>)}</tr></thead>
          <tbody>{caps.map((c) => (
            <tr key={c} className="border-b border-line/50 hover:bg-raised/50">
              <td className="sticky left-0 bg-surface px-3 py-1.5"><div className="font-mono text-ink">{c}</div><div className="text-2xs text-faint max-w-xs">{meta.capabilities[c]}</div></td>
              {meta.roles.map((r) => { const cur = draft[r.id] ?? r.capabilities; const on = cur.includes(c);
                return <td key={r.id} className="text-center"><input type="checkbox" aria-label={`${r.name}: ${c}`} checked={on}
                  onChange={() => setDraft({ ...draft, [r.id]: on ? cur.filter((x) => x !== c) : [...cur, c] })} /></td>; })}
            </tr>))}
            <tr><td className="sticky left-0 bg-surface" />{meta.roles.map((r) => <td key={r.id} className="px-2 py-2 text-center">
              <button className="btn-primary !px-2 !py-1 text-2xs" disabled={!draft[r.id] || save.isPending} onClick={() => save.mutate(r)}>Save</button></td>)}</tr>
          </tbody></table>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ sources */
interface Src { id: number; name: string; kind: string; mode: string; enabled: boolean; status: string; status_detail: string | null; is_demo: boolean; owner: string | null;
  last_synced_at: string | null; conversations: number; last_run: { status: string; started_at: string; messages_new: number } | null }
interface Run { id: number; source_id: number; trigger: string; status: string; started_at: string; finished_at: string | null; conversations: number; new: number; updated: number; skipped: number; error: string | null; log: string[] }
interface AConv { id: number; name: string; kind: string; department: string | null; department_id: number | null; policy: string; audience: string; membership_type: string | null; sync_enabled: boolean; is_demo: boolean; members: number; last_synced_at: string | null }

function SourcesTab({ meta }: { meta: Meta }) {
  const qc = useQueryClient();
  const src = useApi<Src[]>(["admin-sources"], "/api/admin/sources", { refetchInterval: 5000 });
  const runs = useApi<Run[]>(["admin-runs"], "/api/admin/sync-runs", { refetchInterval: 5000 });
  const convs = useApi<AConv[]>(["admin-convs"], "/api/admin/conversations");
  const [open, setOpen] = useState(false);
  const [runOpen, setRunOpen] = useState<number | null>(null);
  const sync = useMutation({ mutationFn: (id: number) => api.post(`/api/admin/sources/${id}/sync`, {}), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-runs"] }); qc.invalidateQueries({ queryKey: ["admin-sources"] }); } });
  const toggle = useMutation({ mutationFn: (s: Src) => api.patch(`/api/admin/sources/${s.id}`, { enabled: !s.enabled }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-sources"] }) });
  const patchConv = useMutation({ mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) => api.patch(`/api/admin/conversations/${id}`, body), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-convs"] }) });
  const reset = useMutation({ mutationFn: () => api.post("/api/admin/demo/reset", {}), onSuccess: () => qc.invalidateQueries() });
  const { data: me } = useMe();
  return (
    <div className="space-y-5">
      <Panel eyebrow="Microsoft Teams" title="Data sources" action={<div className="flex gap-2">
        {me?.demo_mode && <button className="btn-ghost text-xs" disabled={reset.isPending} onClick={() => confirm("Rebuild all demonstration data? Live data is untouched.") && reset.mutate()}><RotateCcw size={13} />{reset.isPending ? "Rebuilding…" : "Reset demo data"}</button>}
        <button className="btn-primary text-xs" disabled={!meta.microsoft_configured} title={meta.microsoft_configured ? "" : "Configure Microsoft Entra ID first"} onClick={() => setOpen(true)}><Plus size={13} />Connect source</button></div>}>
        {!meta.microsoft_configured && <div className="mb-4"><Note tone="amber">Live sources need a Microsoft Entra app registration (see docs/MICROSOFT_INTEGRATION.md). Until then, only the clearly-labelled demonstration source exists — NexSight never presents simulated data as live Teams data.</Note></div>}
        {src.isLoading ? <PageSkeleton /> : src.data && src.data.length ? (
          <div className="grid gap-3 lg:grid-cols-2">{src.data.map((s) => (
            <div key={s.id} className="rounded-xl border border-line p-4">
              <div className="flex items-start gap-2"><div className="min-w-0 flex-1"><div className="font-medium">{s.name}</div>
                <div className="text-xs text-muted">{s.kind.replace(/_/g, " ")} · {s.mode} access{s.owner ? ` · ${s.owner}` : ""}</div></div>
                {s.is_demo ? <DemoBadge /> : <StatusBadge status={s.status} />}</div>
              {s.status_detail && <p className={clsx("mt-2 text-xs", s.status === "error" ? "text-rose" : "text-muted")}>{s.status_detail}</p>}
              <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
                <div><div className="font-semibold tabular">{s.conversations}</div><div className="text-faint">conversations</div></div>
                <div><div className="font-semibold">{s.last_synced_at ? ago(s.last_synced_at) : "never"}</div><div className="text-faint">last synced</div></div>
                <div><div className="font-semibold tabular">{s.last_run?.messages_new ?? "—"}</div><div className="text-faint">new last run</div></div></div>
              <div className="mt-3 flex gap-2 border-t border-line pt-3">
                <button className="btn-outline text-xs" disabled={!s.enabled || sync.isPending} onClick={() => sync.mutate(s.id)}><RefreshCw size={13} className={clsx(s.status === "running" && "animate-spin")} />{s.is_demo ? "Re-run analysis" : "Sync now"}</button>
                <button className="btn-ghost text-xs" onClick={() => toggle.mutate(s)}>{s.enabled ? "Disable" : "Enable"}</button></div>
            </div>))}</div>) : <Empty title="No sources" />}
      </Panel>

      <Panel eyebrow="History" title="Synchronisation runs" pad={false}>
        {runs.data && runs.data.length ? (
          <div className="divide-y divide-line">{runs.data.slice(0, 15).map((r) => (
            <div key={r.id}>
              <button className="flex w-full items-center gap-3 px-5 py-2.5 text-left text-sm hover:bg-raised/60" onClick={() => setRunOpen(runOpen === r.id ? null : r.id)}>
                {r.status === "success" ? <CheckCircle2 size={15} className="text-mint" /> : (r.status === "error" || r.status === "partial") ? <AlertTriangle size={15} className="text-rose" /> : <RefreshCw size={15} className="animate-spin text-azure" />}
                <span className="w-40 text-xs text-muted">{dateTime(r.started_at)}</span><Badge>{r.trigger}</Badge>
                <span className="text-xs text-muted">{r.conversations} conv · <b className="text-ink">{r.new}</b> new · {r.updated} updated · {r.skipped} duplicates skipped</span>
                {r.error && <span className="ml-auto truncate text-xs text-rose max-w-xs">{r.error}</span>}
              </button>
              {runOpen === r.id && <pre className="mx-5 mb-3 max-h-56 overflow-auto rounded-lg bg-raised p-3 font-mono text-2xs text-muted">{r.log.join("\n") || "No log lines."}</pre>}
            </div>))}</div>) : <Empty title="No runs yet" />}
      </Panel>

      <Panel eyebrow="Access policy" title="Conversations" pad={false}>
        <div className="px-5 pt-3 pb-1"><Note>
          <b>members</b>: raw messages readable only by members. <b>members_and_scope</b>: also readable by leaders whose scope covers the department (standard channels synchronised with application access only). <b>insights_only</b>: nobody reads raw text in NexSight; it contributes only anonymised aggregates.
        </Note></div>
        {convs.data ? (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="text-left text-2xs uppercase tracking-wider text-faint"><tr className="border-b border-line">
            <th className="px-5 py-2">Conversation</th><th>Department</th><th>Audience</th><th>Policy</th><th>Members</th><th>Sync</th></tr></thead>
            <tbody>{convs.data.map((c) => (
              <tr key={c.id} className="border-b border-line/60 last:border-0">
                <td className="px-5 py-2"><div className="font-medium">{c.name}</div><div className="text-2xs text-faint">{c.kind.replace("_", " ")}{c.membership_type ? ` · ${c.membership_type}` : ""}{c.is_demo ? " · demo" : ""}</div></td>
                <td><select className="input !py-1 text-xs w-24" value={c.department_id ?? ""} onChange={(e) => patchConv.mutate({ id: c.id, body: { department_id: e.target.value ? Number(e.target.value) : null } })}>
                  <option value="">—</option>{meta.departments.map((d) => <option key={d.id} value={d.id}>{d.code}</option>)}</select></td>
                <td><select className="input !py-1 text-xs w-32" value={c.audience} onChange={(e) => patchConv.mutate({ id: c.id, body: { audience: e.target.value } })}>{["student_class", "faculty", "leadership", "mixed"].map((x) => <option key={x}>{x}</option>)}</select></td>
                <td><select className="input !py-1 text-xs w-40" value={c.policy} onChange={(e) => patchConv.mutate({ id: c.id, body: { policy: e.target.value } })}>{["members", "members_and_scope", "insights_only"].map((x) => <option key={x}>{x}</option>)}</select></td>
                <td className="tabular text-xs">{c.members}</td>
                <td><input type="checkbox" checked={c.sync_enabled} aria-label="Sync enabled" onChange={(e) => patchConv.mutate({ id: c.id, body: { sync_enabled: e.target.checked } })} /></td>
              </tr>))}</tbody></table></div>) : <div className="p-5"><PageSkeleton /></div>}
      </Panel>
      {open && <NewSource onClose={() => setOpen(false)} />}
    </div>
  );
}

function NewSource({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ name: "", kind: "teams_channels", mode: "application" });
  const [teams, setTeams] = useState<string[]>([]);
  const disc = useApi<{ id: string; name: string }[]>(["discover", f.mode], f.kind === "teams_channels" ? `/api/admin/sources/discover?mode=${f.mode}` : null, { retry: false });
  const create = useMutation({ mutationFn: () => api.post("/api/admin/sources", { ...f, config: f.kind === "teams_channels" ? { team_ids: teams } : {} }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-sources"] }); onClose(); } });
  return (
    <Modal open onClose={onClose} title="Connect a Microsoft Teams source" footer={<>
      {create.error && <span className="mr-auto text-xs text-rose">{(create.error as Error).message}</span>}
      <button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={f.name.length < 2 || create.isPending} onClick={() => create.mutate()}>Create source</button></>}>
      <div className="space-y-3">
        <Field label="Name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Department Teams" /></Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Content"><select className="input" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, mode: e.target.value === "chats" ? "delegated" : f.mode })}>
            <option value="teams_channels">Team channels</option><option value="chats">Chats (your own)</option><option value="meeting_transcripts">Meeting transcripts</option></select></Field>
          <Field label="Access"><select className="input" value={f.mode} disabled={f.kind === "chats"} onChange={(e) => setF({ ...f, mode: e.target.value })}>
            <option value="application">Application (admin consent)</option><option value="delegated">Delegated (your account)</option></select></Field>
        </div>
        {f.kind === "teams_channels" && <Field label="Teams to include">
          {disc.isLoading ? <p className="text-xs text-muted">Discovering Teams…</p> : disc.error ? <p className="text-xs text-rose">{(disc.error as Error).message}</p> : (
            <div className="max-h-48 space-y-1 overflow-y-auto">{(disc.data ?? []).map((t) => (
              <label key={t.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={teams.includes(t.id)} onChange={(e) => setTeams(e.target.checked ? [...teams, t.id] : teams.filter((x) => x !== t.id))} />{t.name}</label>))}</div>)}
        </Field>}
        <Note tone="amber">Application access to channel messages and transcripts requires tenant admin consent and may be subject to Microsoft's protected-API and metered-API requirements. Chats are only ever read with the signed-in owner's delegated access.</Note>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ audit */
interface Aud { id: number; at: string; user: string; action: string; target: string; detail: Record<string, unknown>; ip: string | null }
function AuditTab() {
  const [action, setAction] = useState("");
  const { data, isLoading, error } = useApi<Aud[]>(["audit", action], `/api/admin/audit${qs({ action: action || undefined })}`);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">{["", "auth", "admin", "security", "report", "issue", "signal", "assistant", "conversation"].map((a) => (
        <button key={a} onClick={() => setAction(a)} className={clsx("chip border", action === a ? "border-lav/50 bg-lav/12 text-lav" : "border-line text-muted")}>{a || "all"}</button>))}</div>
      {isLoading ? <PageSkeleton /> : error || !data ? <ErrorState error={error} /> : (
        <div className="panel overflow-x-auto"><table className="w-full text-sm"><thead className="text-left text-2xs uppercase tracking-wider text-faint"><tr className="border-b border-line">
          <th className="px-4 py-2">When</th><th>Who</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
          <tbody>{data.map((a) => (
            <tr key={a.id} className="border-b border-line/60 last:border-0 align-top">
              <td className="px-4 py-2 whitespace-nowrap text-xs text-muted">{dateTime(a.at)}</td><td className="pr-3 text-xs">{a.user}</td>
              <td className="pr-3"><span className="font-mono text-xs text-lav">{a.action}</span></td><td className="pr-3 font-mono text-2xs text-muted">{a.target}</td>
              <td className="pr-4 font-mono text-2xs text-faint max-w-md truncate" title={JSON.stringify(a.detail)}>{Object.keys(a.detail ?? {}).length ? JSON.stringify(a.detail) : ""}</td>
            </tr>))}</tbody></table>{!data.length && <Empty title="No audit entries" />}</div>)}
    </div>
  );
}

/* ------------------------------------------------------------------ retention */
function RetentionTab() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useApi<{ message_days: number; oldest_message: string | null; redacted: number }>(["retention"], "/api/admin/retention");
  const [days, setDays] = useState<number | null>(null);
  const save = useMutation({ mutationFn: () => api.put("/api/admin/retention", { message_days: days }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["retention"] }); setDays(null); } });
  const purge = useMutation({ mutationFn: () => api.post<{ redacted: number; cutoff: string }>("/api/admin/retention/purge", {}), onSuccess: () => qc.invalidateQueries({ queryKey: ["retention"] }) });
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} />;
  const v = days ?? data.message_days;
  return (
    <div className="grid gap-5 md:grid-cols-2 max-w-4xl">
      <Panel eyebrow="Policy" title="Message retention">
        <Field label="Keep message text for (days)" hint="30–3650 days. After this, message bodies are redacted; aggregated statistics, issues and audit entries remain.">
          <input type="number" min={30} max={3650} className="input w-40" value={v} onChange={(e) => setDays(Number(e.target.value))} /></Field>
        <button className="btn-primary mt-3 text-xs" disabled={days === null || v < 30 || v > 3650 || save.isPending} onClick={() => save.mutate()}>Save policy</button>
      </Panel>
      <Panel eyebrow="Status" title="Stored content">
        <dl className="space-y-1 text-sm"><div className="flex justify-between"><dt className="text-muted">Oldest unredacted message</dt><dd>{data.oldest_message ? dateTime(data.oldest_message) : "—"}</dd></div>
          <div className="flex justify-between"><dt className="text-muted">Redacted messages</dt><dd className="tabular">{data.redacted}</dd></div></dl>
        <button className="btn-outline mt-4 text-xs" disabled={purge.isPending} onClick={() => confirm(`Redact message text older than ${data.message_days} days now? This cannot be undone.`) && purge.mutate()}><Archive size={13} />Apply retention now</button>
        {purge.data && <p className="mt-2 text-xs text-mint">{purge.data.redacted} message(s) redacted.</p>}
        <p className="mt-3 text-2xs text-faint">Retention also runs daily via the scheduled worker.</p>
      </Panel>
    </div>
  );
}
