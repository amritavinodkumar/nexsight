import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, Eye, EyeOff, KeyRound, Loader2, Lock, MessagesSquare, ShieldCheck, TriangleAlert, UserRound, Briefcase, PlugZap } from "lucide-react";
import { api, ApiError, setCsrf } from "../lib/api";
import type { Me, Profile, TeamsStatus } from "../lib/types";
import { emptyProfile, pendingProfile, profileValid } from "../lib/profile";
import { ProfileForm } from "../components/ProfileForm";
import { Logo } from "../components/Layout";
import { Backdrop } from "../components/Backdrop";
import { MsLogo } from "./Login";

type Step = "about" | "work" | "connect" | "syncing";
const STEPS: { key: Step; label: string; icon: typeof UserRound }[] = [
  { key: "about", label: "About you", icon: UserRound }, { key: "work", label: "Your work", icon: Briefcase },
  { key: "connect", label: "Connect Teams", icon: PlugZap }, { key: "syncing", label: "First analysis", icon: MessagesSquare },
];

const AADSTS: Record<string, string> = {
  AADSTS65001: "Your organisation requires an administrator to approve NexSight before you can grant it access. Ask your Microsoft 365 administrator to grant consent for the app, then try again.",
  AADSTS90094: "Your organisation requires an administrator to approve NexSight before you can grant it access. Ask your Microsoft 365 administrator to grant consent for the app, then try again.",
  AADSTS65004: "You declined the permission request. NexSight can't read your Teams without it — you can try again whenever you're ready.",
  AADSTS50105: "Your account isn't assigned to the NexSight app in your organisation. Ask your administrator to assign you.",
  AADSTS700016: "This server's Microsoft app registration wasn't found in your organisation. The administrator should check the client ID and tenant.",
  AADSTS50020: "This account belongs to a different organisation than the one NexSight is registered for.",
  AADSTS50011: "The redirect URI isn't registered for this app. The administrator must add it in the Entra app registration.",
};

export default function Welcome() {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ["auth-config"], queryFn: () => api.get<{ demo_mode: boolean; microsoft_configured: boolean }>("/api/auth/config") });
  const meQ = useQuery({ queryKey: ["me"], retry: false, staleTime: 30_000,
    queryFn: async () => { const me = await api.get<Me>("/api/me"); setCsrf(me.csrf_token); return me; } });
  const me = meQ.data;
  const signedIn = !!me;
  const justConnected = params.get("connected") === "1";
  const [profile, setProfile] = useState<Profile>(() => pendingProfile.get() ?? emptyProfile());
  const [step, setStep] = useState<Step>(justConnected ? "syncing" : "about");
  const [saveError, setSaveError] = useState<string | null>(null);
  const saved = useRef(false);

  // once signed in: persist the profile entered before sign-in, or pre-fill from the account
  useEffect(() => {
    if (!me || saved.current) return;
    saved.current = true;
    const pending = pendingProfile.get();
    if (pending && profileValid(pending)) {
      api.put("/api/me/profile", pending).then(() => { pendingProfile.clear(); qc.invalidateQueries({ queryKey: ["me"] }); })
        .catch((e) => setSaveError(e instanceof ApiError ? e.message : "Could not save your profile"));
    } else if (me.profile) {
      setProfile({ ...emptyProfile(), ...me.profile });
    } else {
      setProfile((p) => ({ ...p, preferred_name: p.preferred_name || me.user.name.split(" ")[0] }));
    }
  }, [me, qc]);

  // a returning, fully set-up user has nothing to do here
  useEffect(() => {
    if (me && !justConnected && me.onboarding.profile_complete && me.onboarding.teams_connected && !params.get("error")) nav("/", { replace: true });
  }, [me, justConnected, nav, params]);

  const error = params.get("error");
  const code = params.get("code");
  const goConnect = () => {
    pendingProfile.set(profile);
    window.location.href = "/api/auth/login?intent=connect";
  };
  const finishSignedIn = async () => {
    setSaveError(null);
    try {
      await api.put("/api/me/profile", profile);
      pendingProfile.clear();
      await qc.invalidateQueries({ queryKey: ["me"] });
      if (me?.onboarding.teams_connected) nav("/");
      else setStep("connect");
    } catch (e) { setSaveError(e instanceof ApiError ? e.message : "Could not save your profile"); }
  };

  const idx = STEPS.findIndex((s) => s.key === step);
  return (
    <div className="relative min-h-screen">
      <Backdrop />
      <div className="mx-auto max-w-[920px] px-5 py-8 md:py-12">
        <header className="flex items-center justify-between">
          <div className="flex items-center gap-3"><Logo size={36} /><span className="font-display text-lg font-bold tracking-tight">NexSight</span></div>
          {!signedIn && <Link to="/login" className="btn-ghost text-sm">Already set up? Sign in</Link>}
          {signedIn && <span className="text-xs text-muted">Signed in as <b className="text-ink">{me.user.name}</b></span>}
        </header>

        <ol className="mt-8 grid grid-cols-4 gap-2" aria-label="Progress">
          {STEPS.map((s, i) => (
            <li key={s.key} className="min-w-0">
              <div className={clsx("h-1.5 rounded-full transition-colors", i <= idx ? "bg-lav" : "bg-raised")} />
              <div className={clsx("mt-2 flex items-center gap-1.5 text-xs truncate", i === idx ? "text-ink font-semibold" : "text-faint")}>
                {i < idx ? <Check size={12} className="text-mint shrink-0" /> : <s.icon size={12} className="shrink-0" />}<span className="truncate">{s.label}</span>
              </div>
            </li>))}
        </ol>

        <main className="panel mt-6 p-6 md:p-9 !rounded-[28px] animate-rise">
          {error && step !== "syncing" && (
            <div className="mb-6 rounded-2xl border border-rose/30 bg-rose/8 p-4 text-sm">
              <div className="flex items-center gap-2 font-semibold text-rose"><TriangleAlert size={16} />Microsoft sign-in didn't complete</div>
              <p className="mt-1 text-muted">{(code && AADSTS[code]) || `Microsoft returned “${error.replace(/_/g, " ")}”${code ? ` (${code})` : ""}. Please try again.`}</p>
              <button className="mt-2 text-xs text-faint hover:text-ink" onClick={() => { params.delete("error"); params.delete("code"); params.delete("intent"); setParams(params); setStep("connect"); }}>Dismiss</button>
            </div>)}

          {step === "about" && (<>
            <h1 className="text-[30px] md:text-[38px] font-medium leading-tight tracking-[-0.03em]">Let's get to know you</h1>
            <p className="mt-2 max-w-2xl text-muted">NexSight reads your Microsoft Teams the way a good assistant would — knowing who you are and what you look after.
              Tell us about your role so it can point out what matters to <em>you</em>.</p>
            <div className="mt-7"><ProfileForm value={profile} onChange={setProfile} sections={["about"]} /></div>
            <Footer>
              <span className="text-xs text-faint flex items-center gap-1.5"><Lock size={12} />Stays in this browser until you sign in.</span>
              <button className="btn-primary" disabled={!profileValid(profile)} onClick={() => setStep("work")}>Continue<ArrowRight size={15} /></button>
            </Footer>
          </>)}

          {step === "work" && (<>
            <h1 className="text-[30px] md:text-[38px] font-medium leading-tight tracking-[-0.03em]">What do you handle?</h1>
            <p className="mt-2 max-w-2xl text-muted">This decides which conversations NexSight brings forward first — questions about your subjects,
              your exams, your department. You can change it any time in Settings.</p>
            <div className="mt-7"><ProfileForm value={profile} onChange={setProfile} sections={["work"]} /></div>
            {saveError && <p className="mt-4 text-sm text-rose">{saveError}</p>}
            <Footer>
              <button className="btn-ghost" onClick={() => setStep("about")}><ArrowLeft size={15} />Back</button>
              {signedIn ? <button className="btn-primary" onClick={finishSignedIn}>Save and continue<ArrowRight size={15} /></button>
                : <button className="btn-primary" onClick={() => { pendingProfile.set(profile); setStep("connect"); }}>Continue<ArrowRight size={15} /></button>}
            </Footer>
          </>)}

          {step === "connect" && <ConnectStep configured={!!cfg.data?.microsoft_configured} loading={cfg.isLoading}
            onBack={() => setStep("work")} onConnect={goConnect} name={profile.preferred_name || ""} />}

          {step === "syncing" && <Syncing saveError={saveError} onDone={() => { qc.invalidateQueries(); nav("/"); }} />}
        </main>
        <p className="mt-6 text-center text-2xs text-faint">What you tell NexSight about yourself personalises your own view. It never grants access to anyone else's
          conversations — institutional roles are assigned only by your administrator.</p>
      </div>
    </div>
  );
}

function Footer({ children }: { children: React.ReactNode }) {
  return <div className="mt-9 flex flex-wrap items-center justify-between gap-3 border-t border-line/60 pt-5">{children}</div>;
}

function ConnectStep({ configured, loading, onBack, onConnect, name }: { configured: boolean; loading: boolean; onBack: () => void; onConnect: () => void; name: string }) {
  return (<>
    <h1 className="text-[30px] md:text-[38px] font-medium leading-tight tracking-[-0.03em]">{name ? `Great, ${name}. ` : ""}Now connect Microsoft Teams</h1>
    <p className="mt-2 max-w-2xl text-muted">You'll sign in on Microsoft's own page. Microsoft verifies who you are — NexSight never sees your password —
      and then asks you to allow read-only access to your Teams.</p>
    <div className="mt-7 grid gap-3 md:grid-cols-2">
      <div className="tile p-4">
        <div className="flex items-center gap-2 text-sm font-semibold"><Eye size={15} className="text-mint" />NexSight will be able to read</div>
        <ul className="mt-2 space-y-1.5 text-sm text-muted">
          <li>• Your basic profile (name, email, job title)</li>
          <li>• Your 1:1, group and meeting chats</li>
          <li>• The teams and channels you belong to (names only)</li>
        </ul>
      </div>
      <div className="tile p-4">
        <div className="flex items-center gap-2 text-sm font-semibold"><EyeOff size={15} className="text-rose" />NexSight will never</div>
        <ul className="mt-2 space-y-1.5 text-sm text-muted">
          <li>• Send, edit or delete messages for you</li>
          <li>• Show your chats to anyone else</li>
          <li>• Judge or report you or anyone in your chats</li>
        </ul>
      </div>
    </div>
    <p className="mt-4 flex items-start gap-2 text-xs text-faint"><ShieldCheck size={14} className="mt-0.5 shrink-0" />
      Messages inside team channels need your Microsoft 365 administrator's approval. You can turn that on later from “My Microsoft Teams”.</p>
    {!configured && !loading && (
      <div className="mt-5 rounded-2xl border border-amber/40 bg-amber/10 p-4 text-sm">
        <div className="flex items-center gap-2 font-semibold"><KeyRound size={15} />Microsoft sign-in isn't set up on this server yet</div>
        <p className="mt-1 text-muted">The person running NexSight needs to register it in Microsoft Entra ID and add the tenant ID, client ID and secret to
          the server's <code>.env</code> file. The steps are in <code>docs/MICROSOFT_INTEGRATION.md</code>. Your answers so far are saved in this browser.</p>
      </div>)}
    <Footer>
      <button className="btn-ghost" onClick={onBack}><ArrowLeft size={15} />Back</button>
      <button onClick={onConnect} disabled={!configured}
        className={clsx("inline-flex items-center gap-3 rounded-full px-5 py-3 text-sm font-semibold transition",
          configured ? "bg-ink text-canvas hover:bg-ink/85" : "bg-raised text-faint cursor-not-allowed")}>
        <MsLogo />Sign in with Microsoft &amp; connect Teams
      </button>
    </Footer>
  </>);
}

function Syncing({ onDone, saveError }: { onDone: () => void; saveError: string | null }) {
  const st = useQuery({ queryKey: ["my-teams"], queryFn: () => api.get<TeamsStatus>("/api/me/teams"), refetchInterval: (q) => {
    const d = q.state.data;
    return d && d.source && d.source.status !== "running" && d.runs.length && d.runs[0].finished_at ? false : 2000;
  } });
  const d = st.data;
  const run = d?.runs[0];
  const done = !!(run && run.finished_at && d?.source?.status !== "running");
  const failed = done && run?.status === "error";
  const warnings = run?.log.filter((l) => l.level === "warn") ?? [];
  return (<>
    <div className={clsx("grid h-12 w-12 place-items-center rounded-full text-on-accent", failed ? "bg-rose" : done ? "bg-mint" : "bg-lav")}>
      {failed ? <TriangleAlert size={22} /> : done ? <CheckCircle2 size={22} /> : <Loader2 size={22} className="animate-spin" />}
    </div>
    <h1 className="mt-4 text-[30px] md:text-[38px] font-medium leading-tight tracking-[-0.03em]">
      {failed ? "We couldn't read your Teams yet" : done ? "You're all set" : "Reading your Teams…"}</h1>
    <p className="mt-2 max-w-2xl text-muted">
      {failed ? (run?.error || "Microsoft refused the request.")
        : done ? "Your chats have been synchronised and analysed. NexSight keeps them up to date in the background."
        : "Your Microsoft account is verified. NexSight is fetching your recent chats and analysing them — this usually takes under a minute."}</p>
    <div className="mt-6 grid grid-cols-3 gap-3">
      {[["Chats", d?.counts.chats], ["Channels", d?.counts.channels], ["Messages", d?.counts.messages]].map(([l, v]) => (
        <div key={l as string} className="tile p-4"><div className="text-xs text-muted">{l}</div><div className="mt-1 font-display text-3xl font-semibold tabular">{v ?? "—"}</div></div>))}
    </div>
    {warnings.length > 0 && <ul className="mt-4 space-y-1 text-xs text-muted">{warnings.map((w, i) => <li key={i}>• {w.msg}</li>)}</ul>}
    {saveError && <p className="mt-4 text-sm text-rose">Your profile couldn't be saved: {saveError}. You can add it later in Settings.</p>}
    <Footer>
      <span className="text-xs text-faint">{done ? "" : "You can leave this page — syncing continues."}</span>
      <button className="btn-primary" onClick={onDone}>{done ? "Open my dashboard" : "Go to dashboard"}<ArrowRight size={15} /></button>
    </Footer>
  </>);
}
