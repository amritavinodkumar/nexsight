import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Moon, Sun, ShieldCheck, Check } from "lucide-react";
import { useApp, useMe } from "../lib/app";
import { api } from "../lib/api";
import { Badge, KV, Note, PageHeader, PageSkeleton, Panel, Segmented } from "../components/ui";
import { titleCase } from "../lib/format";
import { ProfileForm } from "../components/ProfileForm";
import { emptyProfile, profileValid } from "../lib/profile";
import type { Profile } from "../lib/types";

const NOTIF: { key: string; label: string; hint: string; cap?: string[] }[] = [
  { key: "query", label: "Student queries", hint: "New questions in your classes and follow-ups.", cap: ["view_own_queries", "view_department_queries"] },
  { key: "signal", label: "Silent Signals", hint: "New or rising recurring concerns in your scope." },
  { key: "issue", label: "Issue updates", hint: "Assignments, status changes and comments.", cap: ["view_issues"] },
  { key: "escalation", label: "Escalation reminders", hint: "Issues past their priority's response window.", cap: ["view_issues"] },
  { key: "security", label: "Security flags", hint: "Potential incidents needing verification.", cap: ["view_security_conduct", "view_security_scam"] },
  { key: "digest", label: "Daily digest", hint: "One summary notification each morning." },
];

export default function SettingsPage() {
  const { data: me } = useMe();
  const { theme, toggleTheme, days, setDays } = useApp();
  const qc = useQueryClient();
  const [prefs, setPrefs] = useState<Record<string, boolean> | null>(null);
  const save = useMutation({ mutationFn: (n: Record<string, boolean>) => api.put("/api/me/preferences", { notifications: n }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["me"] }) });
  if (!me) return <PageSkeleton />;
  const current = prefs ?? Object.fromEntries(NOTIF.map((n) => [n.key, me.notification_prefs[n.key] ?? true]));
  const caps = me.scope.capabilities;
  const visible = NOTIF.filter((n) => !n.cap || n.cap.some((c) => caps.includes(c)));
  const s = me.scope;
  return (
    <div className="space-y-5 max-w-4xl">
      <PageHeader eyebrow="Settings" title="Your workspace" subtitle="Personal preferences, and a transparent view of what NexSight lets you see and why." />
      <div className="grid gap-5 md:grid-cols-2">
        <Panel eyebrow="Appearance" title="Theme & defaults">
          <div className="space-y-4">
            <div className="flex items-center justify-between"><span className="text-sm">Colour mode</span>
              <Segmented value={theme} onChange={(v) => v !== theme && toggleTheme()} options={[{ value: "dark", label: <span className="inline-flex items-center gap-1"><Moon size={12} />Dark</span> }, { value: "light", label: <span className="inline-flex items-center gap-1"><Sun size={12} />Light</span> }]} /></div>
            <div className="flex items-center justify-between"><span className="text-sm">Default period</span>
              <Segmented value={days} onChange={setDays} options={[7, 30, 90].map((d) => ({ value: d, label: `${d}d` }))} /></div>
          </div>
        </Panel>
        <Panel eyebrow="Notifications" title="What should reach you">
          <div className="space-y-1">{visible.map((n) => (
            <label key={n.key} className="flex cursor-pointer items-start gap-3 rounded-lg p-2 hover:bg-raised">
              <input type="checkbox" className="mt-1 accent-[rgb(var(--lav))]" checked={current[n.key]} onChange={(e) => setPrefs({ ...current, [n.key]: e.target.checked })} />
              <span><span className="text-sm font-medium">{n.label}</span><span className="block text-xs text-muted">{n.hint}</span></span>
            </label>))}</div>
          <div className="mt-3 flex items-center gap-3"><button className="btn-primary text-xs" disabled={!prefs || save.isPending} onClick={() => prefs && save.mutate(prefs)}>Save preferences</button>
            {save.isSuccess && !prefs ? null : save.isSuccess && <span className="inline-flex items-center gap-1 text-xs text-mint"><Check size={13} />Saved</span>}</div>
        </Panel>
      </div>
      <ProfilePanel initial={me.profile} />
      <Panel eyebrow={<span className="inline-flex items-center gap-1.5"><ShieldCheck size={11} />Authorization transparency</span>} title="Why you see what you see">
        <div className="grid gap-6 md:grid-cols-2">
          <div>
            <KV k="Signed in via" v={me.auth_method === "entra" ? "Microsoft Entra ID" : "Demonstration identity"} />
            <KV k="Identity verified" v={me.user.mapping_verified ? "Yes" : "Pending administrator verification"} />
            <KV k="Insight scope" v={titleCase(s.insight_scope)} />
            <KV k="Departments" v={s.department_ids === null ? "All" : me.departments.map((d) => `${d.code} (${d.relation})`).join(", ") || "—"} />
            <KV k="Conversations you're a member of" v={s.conversations_member} />
            <KV k="Conversations readable in full" v={s.conversations_readable} />
          </div>
          <div>
            <div className="eyebrow mb-2">Roles & where they come from</div>
            <div className="space-y-1.5">{me.roles.map((r) => (
              <div key={r.key + r.source} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
                <span>{r.name}</span><Badge tone={r.source === "admin" ? "amber" : "azure"}>{r.source === "entra_app_role" ? "Entra app role" : r.source === "entra_group" ? "Entra group" : r.source === "demo" ? "Demo claim" : r.source === "bootstrap" ? "Server bootstrap" : "Admin assignment"}</Badge></div>))}
              {!me.roles.length && <p className="text-sm text-muted">No institutional role yet — you see only your own Teams conversations. Your profile above never changes this; an administrator assigns roles.</p>}</div>
            <div className="eyebrow mt-4 mb-2">Capabilities</div>
            <div className="flex flex-wrap gap-1.5">{s.capabilities.map((c) => <span key={c} className="chip bg-raised text-muted font-mono text-2xs">{c}</span>)}</div>
          </div>
        </div>
        <div className="mt-4"><Note>Effective access is the intersection of your Microsoft membership, your roles' capabilities, your department/teaching assignments and each conversation's policy. Conversations you are not part of contribute only aggregated insights unless policy allows otherwise. Every check happens on the server.</Note></div>
      </Panel>
    </div>
  );
}

function ProfilePanel({ initial }: { initial: Profile | null }) {
  const qc = useQueryClient();
  const [p, setP] = useState<Profile>(() => ({ ...emptyProfile(), ...(initial ?? {}) }));
  const [dirty, setDirty] = useState(false);
  const save = useMutation({ mutationFn: () => api.put("/api/me/profile", p),
    onSuccess: () => { setDirty(false); qc.invalidateQueries({ queryKey: ["me"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); } });
  return (
    <div id="profile">
      <Panel eyebrow="About you" title="Your role and responsibilities">
        <p className="mb-5 text-sm text-muted">NexSight uses this to decide what in your own Teams to bring forward. It's self-described, so it personalises your view but never grants access to other people's conversations.</p>
        <ProfileForm value={p} onChange={(v) => { setP(v); setDirty(true); }} />
        <div className="mt-5 flex items-center gap-3">
          <button className="btn-primary text-xs" disabled={!dirty || !profileValid(p) || save.isPending} onClick={() => save.mutate()}>Save profile</button>
          {save.isSuccess && !dirty && <span className="inline-flex items-center gap-1 text-xs text-mint"><Check size={13} />Saved</span>}
          {save.isError && <span className="text-xs text-rose">{(save.error as Error).message}</span>}
        </div>
      </Panel>
    </div>
  );
}
