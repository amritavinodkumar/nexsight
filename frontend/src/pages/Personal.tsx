import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowRight, AtSign, BookOpen, Check, CheckCircle2, EyeOff, Inbox, Loader2, MessagesSquare, PlugZap, Sparkles, ShieldAlert,
  Users, ExternalLink, Pencil, Hash, UserRound } from "lucide-react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import type { Me, Profile, TeamsStatus, WaitingItem } from "../lib/types";
import { RESPONSIBILITIES } from "../lib/profile";
import { ActivityArea } from "../components/charts";
import { Badge, Empty, Panel, StatCard } from "../components/ui";
import { ago, catColor, dateTime } from "../lib/format";
import { MsLogo } from "./Login";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Dash = any;

const KIND_ICON: Record<string, typeof Users> = { one_on_one: UserRound, group_chat: Users, meeting: MessagesSquare, channel: Hash };

function greetingName(me: Me, p: Profile | null) {
  return (p?.preferred_name || me.user.name.split(" ")[0]).trim();
}

/** The signed-in person's own Teams, read in light of what they told NexSight about their work. */
export function PersonalDesk({ me, d }: { me: Me; d: Dash }) {
  const { askAssistant } = useApp();
  const p: Profile | null = d.profile;
  const conn: TeamsStatus = d.connection;
  const running = conn.source?.status === "running";
  const st = d.stats ?? {};
  const lines: string[] = d.narrative ?? [];

  return (
    <div className="space-y-5">
      <section className="animate-rise">
        <h1 className="text-[34px] md:text-[46px] leading-[1.05] font-medium tracking-[-0.03em]">Welcome back, {greetingName(me, p)}!</h1>
        <p className="mt-2 text-sm text-muted">
          {p?.position ? <>{p.position}{p.department && <> · {p.department}</>}{p.institution_name && <> · {p.institution_name}</>}</> : "Your workspace"}
          {" "}· your Microsoft Teams · {dateTime(d.generated_at)}
        </p>
        {conn.connected && (
          <div className="mt-7 grid grid-cols-2 gap-3 md:gap-4 xl:grid-cols-4">
            <StatCard label="May need your reply" value={st.waiting} icon={<Inbox size={18} />} tone="amber" sub="questions from others" />
            <StatCard label="Active conversations" value={st.conversations} icon={<MessagesSquare size={18} />} tone="lav" sub={`in the last ${d.days} days`} />
            <StatCard label="Messages" value={st.messages} icon={<Sparkles size={18} />} tone="azure" sub="analysed by NexSight" />
            <StatCard label="People" value={st.people} icon={<Users size={18} />} tone="mint" sub="who messaged you" />
          </div>)}
      </section>

      {!conn.connected ? <ConnectCard configured={conn.microsoft_configured} /> : (
        <>
          <section className="panel animate-rise p-5 md:p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="max-w-3xl">
                <div className="eyebrow flex items-center gap-2"><Sparkles size={14} />Your briefing</div>
                {lines[0] && <p className="mt-2 text-[18px] leading-relaxed">{lines[0]}</p>}
                {lines.slice(1).map((s, i) => <p key={i} className="mt-1 text-sm text-muted">{s}</p>)}
                {running && <p className="mt-2 inline-flex items-center gap-2 text-xs text-lav"><Loader2 size={13} className="animate-spin" />Synchronising your Teams…</p>}
              </div>
              <button className="btn-outline" onClick={() => askAssistant("Which questions in my chats still need my reply?")}><Sparkles size={14} />Ask NexSight AI</button>
            </div>
            <ProfileStrip p={p} />
          </section>

          <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5">
            <Panel eyebrow="Mentions first, then your subjects" title="May be waiting for you"
              action={<Link to="/my-teams" className="btn-ghost text-xs">Connection<ArrowRight size={13} /></Link>}>
              <WaitingList items={d.waiting ?? []} />
            </Panel>
            <div className="space-y-5">
              <Panel eyebrow="What your chats are about" title="Topics">
                <Topics cats={d.categories ?? []} hasFocus={(d.focus ?? []).length > 0} />
              </Panel>
              {(d.subjects ?? []).length > 0 && (
                <Panel eyebrow="From your profile" title="Your subjects">
                  <ul className="space-y-2">{d.subjects.map((s: any) => (
                    <li key={s.subject} className="flex items-center gap-3 text-sm">
                      <BookOpen size={15} className="text-lav shrink-0" /><span className="flex-1 font-medium">{s.subject}</span>
                      <span className="text-xs text-muted tabular">{s.mentions} mentions · {s.questions} questions</span>
                      {s.waiting > 0 && <Badge tone="amber">{s.waiting} waiting</Badge>}
                    </li>))}</ul>
                </Panel>)}
            </div>
          </div>

          {d.scam_warnings?.length > 0 && (
            <Panel eyebrow="Stay safe" title="Messages that look like phishing or scams">
              <ul className="space-y-2">{d.scam_warnings.map((w: any) => (
                <li key={w.message_id} className="tile flex items-start gap-3 p-3 text-sm">
                  <ShieldAlert size={16} className="mt-0.5 text-rose shrink-0" />
                  <div className="min-w-0 flex-1"><p className="line-clamp-2">“{w.text}”</p><p className="mt-1 text-xs text-faint">{w.conversation} · {ago(w.at)}</p></div>
                </li>))}</ul>
              <p className="mt-3 text-2xs text-faint">Flagged automatically from wording and links — it may be wrong. Don't click links or share passwords, OTPs or payment details until you've verified the sender another way.</p>
            </Panel>)}

          <div className="grid grid-cols-1 xl:grid-cols-[1fr_1.3fr] gap-5">
            <Panel eyebrow="Where the conversation is" title="Your busiest conversations">
              {(d.conversations ?? []).length ? (
                <ul className="space-y-1">{d.conversations.map((c: any) => {
                  const Icon = KIND_ICON[c.kind] ?? MessagesSquare;
                  return (
                    <li key={c.id}>
                      <Link to={`/conversations/${c.id}`} className="flex items-center gap-3 rounded-xl px-2 py-2 text-sm hover:bg-raised">
                        <span className="grid h-8 w-8 place-items-center rounded-full bg-raised"><Icon size={14} /></span>
                        <span className="flex-1 truncate font-medium">{c.name}</span>
                        {c.waiting > 0 && <Badge tone="amber">{c.waiting}</Badge>}
                        <span className="text-xs text-muted tabular">{c.messages} msgs</span>
                      </Link>
                    </li>);
                })}</ul>) : <Empty title="No messages in this period" />}
            </Panel>
            <Panel eyebrow="Last 8 weeks" title="Activity">
              <ActivityArea data={d.activity ?? []} keys={["messages", "questions", "mine"]} height={230}
                labels={{ messages: "All messages", questions: "Questions from others", mine: "Your messages" }} />
            </Panel>
          </div>
        </>)}
    </div>
  );
}

function ProfileStrip({ p }: { p: Profile | null }) {
  if (!p) return (
    <div className="mt-4 flex flex-wrap items-center gap-2 text-sm text-muted">
      Tell NexSight about your role to get a sharper briefing. <Link to="/settings#profile" className="text-lav hover:underline">Add your profile</Link>
    </div>);
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      {p.responsibilities.map((r) => <span key={r} className="rounded-full bg-raised px-3 py-1.5 text-xs font-medium">{RESPONSIBILITIES[r] ?? r}</span>)}
      {p.subjects.map((s, i) => <span key={i} className="rounded-full bg-raised px-3 py-1.5 text-xs"><b>{s.subject}</b>{s.class && <span className="text-faint"> {s.class}</span>}</span>)}
      <Link to="/settings#profile" className="inline-flex items-center gap-1 rounded-full px-2 py-1.5 text-xs text-faint hover:text-ink"><Pencil size={12} />Edit</Link>
      <span className="ml-auto text-2xs text-faint">Self-described · used only to personalise your view</span>
    </div>);
}

function WaitingList({ items }: { items: WaitingItem[] }) {
  const qc = useQueryClient();
  const mark = useMutation({ mutationFn: ({ id, state }: { id: number; state: string }) => api.put(`/api/me/waiting/${id}`, { state }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dashboard"] }) });
  if (!items.length) return <Empty icon={<CheckCircle2 size={18} />} title="Nothing seems to be waiting">No questions from others in your chats appear to need your reply.</Empty>;
  return (
    <>
      <ul className="space-y-2">{items.map((w) => (
        <li key={w.message_id} className={clsx("tile p-3.5", mark.isPending && mark.variables?.id === w.message_id && "opacity-50")}>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-ink">{w.sender ?? "Someone"}</span>
            <span className="text-faint">in {w.conversation}</span>
            {w.mentioned && <Badge tone="lav" icon={<AtSign size={10} />}>mentioned you</Badge>}
            {w.matches_profile && w.subject && <Badge tone="cyan">{w.subject}</Badge>}
            <span className="ml-auto text-faint">{ago(w.asked_at)}</span>
          </div>
          <p className="mt-1.5 text-sm leading-relaxed line-clamp-3">{w.text}</p>
          <div className="mt-2 flex flex-wrap items-center gap-1">
            <button className="btn-ghost !px-2.5 !py-1 text-xs" onClick={() => mark.mutate({ id: w.message_id, state: "handled" })}><Check size={13} />Handled</button>
            <button className="btn-ghost !px-2.5 !py-1 text-xs" onClick={() => mark.mutate({ id: w.message_id, state: "not_for_me" })}><EyeOff size={13} />Not for me</button>
            <Link to={`/conversations/${w.conversation_id}?m=${w.message_id}`} className="btn-ghost !px-2.5 !py-1 text-xs">View</Link>
            {w.web_url && <a href={w.web_url} target="_blank" rel="noreferrer" className="btn-ghost !px-2.5 !py-1 text-xs">Open in Teams<ExternalLink size={12} /></a>}
          </div>
        </li>))}</ul>
      <p className="mt-3 text-2xs text-faint">NexSight guesses that a question is waiting when nobody — including you — replied after it. It never replies for you; reply in Teams, or mark it here.</p>
    </>
  );
}

function Topics({ cats, hasFocus }: { cats: { category: string; label: string; value: number; in_focus: boolean }[]; hasFocus: boolean }) {
  if (!cats.length) return <Empty title="Not enough messages yet" />;
  const max = Math.max(...cats.map((c) => c.value));
  return (
    <>
      <ul className="space-y-2.5">{cats.slice(0, 8).map((c) => (
        <li key={c.category} className="text-sm">
          <div className="flex items-center gap-2">
            <span className="flex-1 truncate">{c.label}</span>
            {c.in_focus && <Badge tone="lav">your area</Badge>}
            <span className="tabular font-semibold">{c.value}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-raised"><div className="h-full rounded-full" style={{ width: `${(c.value / max) * 100}%`, background: catColor(c.category) }} /></div>
        </li>))}</ul>
      {!hasFocus && <p className="mt-3 text-2xs text-faint">Add what you handle in Settings and NexSight will highlight your areas.</p>}
    </>
  );
}

function ConnectCard({ configured }: { configured: boolean }) {
  return (
    <section className="panel animate-rise p-8 text-center">
      <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-lav text-on-accent"><PlugZap size={22} /></div>
      <h2 className="mt-4 text-[26px] font-medium tracking-tight">Connect your Microsoft Teams</h2>
      <p className="mx-auto mt-2 max-w-xl text-muted">NexSight needs read-only access to your chats to find questions waiting for you, the topics people raise and
        messages that look unsafe. Only you will see your conversations.</p>
      {configured
        ? <a href="/api/auth/login?intent=connect" className="mt-6 inline-flex items-center gap-3 rounded-full bg-ink px-5 py-3 text-sm font-semibold text-canvas hover:bg-ink/85"><MsLogo />Connect Microsoft Teams</a>
        : <p className="mt-6 text-sm text-amber">Microsoft sign-in isn't configured on this server yet — see docs/MICROSOFT_INTEGRATION.md.</p>}
    </section>
  );
}
