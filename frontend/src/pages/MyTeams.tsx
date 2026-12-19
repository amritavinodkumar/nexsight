import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { CheckCircle2, CircleSlash, Loader2, MessagesSquare, PlugZap, RefreshCw, ShieldCheck, Trash2, Unplug, Users, Hash, TriangleAlert } from "lucide-react";
import { api } from "../lib/api";
import type { TeamsStatus } from "../lib/types";
import { Badge, Empty, ErrorState, Modal, Note, PageHeader, PageSkeleton, Panel, StatCard } from "../components/ui";
import { ago, dateTime } from "../lib/format";
import { MsLogo } from "./Login";

const CHAT_TYPES: { key: string; label: string; hint: string }[] = [
  { key: "oneOnOne", label: "1:1 chats", hint: "Direct conversations with one person" },
  { key: "group", label: "Group chats", hint: "Chats with several people" },
  { key: "meeting", label: "Meeting chats", hint: "Chat threads attached to meetings" },
];
const SCOPE_INFO: Record<string, string> = {
  "User.Read": "Your basic profile", "Chat.Read": "Read your chats", "Team.ReadBasic.All": "List your teams",
  "Channel.ReadBasic.All": "List channels in your teams", "ChannelMessage.Read.All": "Read channel messages (admin approved)",
  "TeamMember.Read.All": "Read team members (admin approved)",
};

export default function MyTeams() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const [confirm, setConfirm] = useState<null | "keep" | "delete">(null);
  const st = useQuery({ queryKey: ["my-teams"], queryFn: () => api.get<TeamsStatus>("/api/me/teams"),
    refetchInterval: (q) => (q.state.data?.source?.status === "running" ? 2000 : false) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["my-teams"] }); qc.invalidateQueries({ queryKey: ["me"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); };
  const sync = useMutation({ mutationFn: () => api.post("/api/me/teams/sync"), onSuccess: refresh });
  const settings = useMutation({ mutationFn: (b: { chat_types?: string[]; include_channels?: boolean }) => api.put("/api/me/teams/settings", b), onSuccess: refresh });
  const disconnect = useMutation({ mutationFn: (del: boolean) => api.del(`/api/me/teams?delete_data=${del}`), onSuccess: () => { setConfirm(null); refresh(); } });

  if (st.isLoading) return <PageSkeleton />;
  if (st.error || !st.data) return <ErrorState error={st.error} />;
  const d = st.data;
  const running = d.source?.status === "running";
  const lastRun = d.runs[0];

  if (!d.connected) {
    return (
      <div className="space-y-5 max-w-3xl">
        <PageHeader eyebrow="My Microsoft Teams" title="Connect your Teams account" subtitle="NexSight analyses your own chats — read-only, visible only to you." />
        <Panel>
          <Empty icon={<PlugZap size={18} />} title={d.source ? "Your Teams account is disconnected" : "Not connected yet"}
            action={d.microsoft_configured
              ? <a href="/api/auth/login?intent=connect" className="inline-flex items-center gap-3 rounded-full bg-ink px-5 py-3 text-sm font-semibold text-canvas hover:bg-ink/85"><MsLogo />Connect Microsoft Teams</a>
              : undefined}>
            {d.microsoft_configured ? "Sign in on Microsoft's page and allow read-only access to your chats and teams."
              : "Microsoft sign-in isn't configured on this server. The administrator needs to register NexSight in Microsoft Entra ID (see docs/MICROSOFT_INTEGRATION.md)."}
          </Empty>
        </Panel>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="My Microsoft Teams" title="Your Teams connection"
        subtitle={<>Read-only access to your own conversations. Only you can see them in NexSight.{d.source?.last_synced_at && <> Last synchronised {ago(d.source.last_synced_at)}.</>}</>}
        actions={<button className="btn-primary" disabled={running || sync.isPending} onClick={() => sync.mutate()}>
          {running ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}{running ? "Syncing…" : "Sync now"}</button>} />

      {params.get("channels") === "1" && (d.channels_enabled
        ? <Note>Channel access granted. Your next sync will include messages from the team channels you belong to.</Note>
        : <Note tone="amber">Channel access wasn't granted. Your Microsoft 365 administrator needs to approve “Read channel messages” for NexSight first.</Note>)}

      <div className="grid grid-cols-2 gap-3 md:gap-4 xl:grid-cols-4">
        <StatCard label="Chats" value={d.counts.chats} icon={<MessagesSquare size={18} />} tone="lav" sub="1:1, group and meeting" />
        <StatCard label="Channels" value={d.counts.channels} icon={<Hash size={18} />} tone="cyan" sub={d.channels_enabled ? "from your teams" : "needs admin approval"} />
        <StatCard label="Messages" value={d.counts.messages} icon={<Users size={18} />} tone="mint" sub="synchronised so far" />
        <StatCard label="Status" value={<span className="text-[22px] md:text-[26px]">{running ? "Syncing" : d.source?.status === "needs_consent" ? "Action needed" : d.source?.status === "error" ? "Error" : "Healthy"}</span>}
          icon={running ? <Loader2 size={18} className="animate-spin" /> : d.source?.status === "idle" ? <CheckCircle2 size={18} /> : <TriangleAlert size={18} />}
          tone={d.source?.status === "idle" || running ? "mint" : "amber"} sub={d.source?.status_detail ?? "automatic sync every few minutes"} />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="What to analyse" title="Chats">
          <div className="space-y-2">
            {CHAT_TYPES.map((c) => {
              const on = d.source?.chat_types.includes(c.key);
              return (
                <label key={c.key} className="tile flex cursor-pointer items-center gap-3 px-4 py-3">
                  <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--lav))]" checked={!!on} disabled={settings.isPending}
                    onChange={() => settings.mutate({ chat_types: on ? d.source!.chat_types.filter((x) => x !== c.key) : [...(d.source?.chat_types ?? []), c.key] })} />
                  <div className="flex-1"><div className="text-sm font-semibold">{c.label}</div><div className="text-xs text-muted">{c.hint}</div></div>
                </label>);
            })}
          </div>
          <p className="mt-3 text-2xs text-faint">Turning a chat type off stops future synchronisation of it. Use “Disconnect and delete” to remove data already synchronised.</p>
        </Panel>

        <Panel eyebrow="Team channels" title="Messages in your teams' channels">
          {d.channels_enabled ? (<>
            <label className="tile flex cursor-pointer items-center gap-3 px-4 py-3">
              <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--lav))]" checked={!!d.source?.include_channels} disabled={settings.isPending}
                onChange={() => settings.mutate({ include_channels: !d.source?.include_channels })} />
              <div className="flex-1"><div className="text-sm font-semibold">Include channel messages</div><div className="text-xs text-muted">Posts and replies in channels of teams you're a member of</div></div>
            </label>
          </>) : (<>
            <p className="text-sm text-muted leading-relaxed">Microsoft treats channel messages as organisation data, so reading them needs your Microsoft 365 administrator to approve
              the <b className="text-ink">ChannelMessage.Read.All</b> permission for NexSight. Once they have, click below and accept.</p>
            <a href="/api/auth/login?intent=channels" className="btn-outline mt-4"><ShieldCheck size={15} />Enable channel messages</a>
          </>)}
        </Panel>

        <Panel eyebrow="Microsoft permissions" title="What you've allowed">
          <ul className="space-y-2">
            {Object.entries(SCOPE_INFO).map(([k, label]) => {
              const on = d.granted_scopes.includes(k);
              return (
                <li key={k} className="flex items-center gap-3 text-sm">
                  {on ? <CheckCircle2 size={16} className="text-mint shrink-0" /> : <CircleSlash size={16} className="text-faint shrink-0" />}
                  <span className={clsx("flex-1", !on && "text-faint")}>{label}</span><code className="text-2xs text-faint">{k}</code>
                </li>);
            })}
          </ul>
          <p className="mt-3 text-2xs text-faint">All permissions are read-only. NexSight cannot send messages. You can also revoke access from your Microsoft account at myapps.microsoft.com.</p>
        </Panel>

        <Panel eyebrow="History" title="Recent synchronisations">
          {d.runs.length ? (
            <ul className="space-y-3">{d.runs.map((r) => (
              <li key={r.id} className="text-sm">
                <div className="flex items-center gap-2">
                  <Badge tone={r.status === "success" ? "mint" : r.status === "partial" ? "amber" : r.status === "running" ? "lav" : "rose"}>{r.status}</Badge>
                  <span className="text-muted">{dateTime(r.started_at)}</span><span className="text-faint text-xs">· {r.trigger}</span>
                  <span className="ml-auto tabular text-xs text-muted">+{r.messages_new} msgs · {r.conversations} convs</span>
                </div>
                {r.error && <p className="mt-1 text-xs text-rose">{r.error}</p>}
                {r.log.map((l, i) => <p key={i} className="mt-1 text-xs text-muted">• {l.msg}</p>)}
              </li>))}</ul>)
            : <Empty title="No synchronisations yet" />}
          {lastRun?.status === "error" && <Note tone="rose">If Microsoft says consent or sign-in is required, reconnect below — your session with Microsoft may have expired.</Note>}
        </Panel>
      </div>

      <Panel eyebrow="Connection" title="Disconnect">
        <div className="flex flex-wrap items-center gap-3">
          <a href="/api/auth/login?intent=connect" className="btn-outline"><RefreshCw size={15} />Reconnect</a>
          <button className="btn-outline" onClick={() => setConfirm("keep")}><Unplug size={15} />Disconnect</button>
          <button className="btn-outline !text-rose !border-rose/40" onClick={() => setConfirm("delete")}><Trash2 size={15} />Disconnect and delete my data</button>
        </div>
      </Panel>

      <Modal open={!!confirm} onClose={() => setConfirm(null)} title={confirm === "delete" ? "Disconnect and delete?" : "Disconnect Teams?"}
        footer={<>
          <button className="btn-ghost" onClick={() => setConfirm(null)}>Cancel</button>
          <button className={confirm === "delete" ? "btn bg-rose text-on-accent" : "btn-primary"} disabled={disconnect.isPending}
            onClick={() => disconnect.mutate(confirm === "delete")}>{confirm === "delete" ? "Delete and disconnect" : "Disconnect"}</button>
        </>}>
        <p className="text-sm text-muted">{confirm === "delete"
          ? "NexSight will forget your Microsoft sign-in and permanently delete the chats, messages and analysis it synchronised from your account."
          : "NexSight will forget your Microsoft sign-in and stop synchronising. Messages already synchronised stay available to you until you delete them."}</p>
      </Modal>
    </div>
  );
}
