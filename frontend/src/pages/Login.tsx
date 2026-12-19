import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FlaskConical, ShieldCheck, Lock, KeyRound, Users, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import clsx from "clsx";
import { api, setCsrf } from "../lib/api";
import { Logo } from "../components/Layout";
import { Backdrop } from "../components/Backdrop";
import { Avatar, Badge, Skeleton } from "../components/ui";

interface Persona { id: number; name: string; title: string; email: string; claims: { app_roles: string[]; group_count: number } }

export default function Login() {
  const cfg = useQuery({ queryKey: ["auth-config"], queryFn: () => api.get<{ demo_mode: boolean; microsoft_configured: boolean }>("/api/auth/config") });
  const personas = useQuery({ queryKey: ["personas"], queryFn: () => api.get<Persona[]>("/api/auth/demo/personas"), enabled: !!cfg.data?.demo_mode });
  const [busy, setBusy] = useState<number | null>(null);
  const [params] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const err = params.get("error");

  const demoLogin = async (id: number) => {
    setBusy(id);
    try {
      const r = await api.post<{ csrf_token: string }>("/api/auth/demo/login", { user_id: id });
      setCsrf(r.csrf_token);
      qc.clear();
      nav("/");
    } finally { setBusy(null); }
  };

  return (
    <div className="relative min-h-screen">
      <Backdrop />
      <div className="mx-auto grid min-h-screen max-w-[1280px] gap-10 px-5 py-8 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:px-10">
      {/* brand side */}
      <div className="hidden lg:flex flex-col justify-between self-stretch py-4">
        <div className="flex items-center gap-3"><Logo size={40} /><span className="font-display text-xl font-bold tracking-tight">NexSight</span></div>
        <div className="max-w-lg">
          <span className="glass inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-medium text-muted"><span className="h-2 w-2 rounded-full bg-mint" />Institutional intelligence for Microsoft Teams</span>
          <h1 className="mt-6 text-[54px] font-medium leading-[1.02] tracking-[-0.035em]">The right information reaches the right authority.</h1>
          <p className="mt-5 text-[15px] text-muted leading-relaxed">NexSight turns authorised Teams conversations into structured, evidence-backed insight —
            shaped by who you are, what you are responsible for, and what Microsoft authorises you to see.</p>
          <div className="mt-8 grid grid-cols-2 gap-3 text-sm">
            <div className="panel p-4"><ShieldCheck size={18} className="text-mint" /><p className="mt-2 text-muted leading-relaxed">Access is the intersection of Microsoft permissions, verified role, assignments and policy.</p></div>
            <div className="panel p-4"><Lock size={18} className="text-lav" /><p className="mt-2 text-muted leading-relaxed">Patterns go to people for judgement. NexSight never accuses, disciplines or messages for anyone.</p></div>
          </div>
        </div>
        <div className="text-2xs text-faint">Every access to sensitive information is audited.</div>
      </div>

      {/* sign-in side */}
      <div className="flex items-center justify-center">
        <div className="panel w-full max-w-[480px] p-6 md:p-8 !rounded-[28px]">
          <div className="lg:hidden mb-6 flex items-center gap-3"><Logo size={36} /><span className="font-display text-lg font-bold tracking-tight">NexSight</span></div>
          <h2 className="text-[30px] font-medium tracking-tight">Sign in</h2>
          <p className="mt-1 text-sm text-muted">Use the Microsoft account you use for Teams.</p>
          {err && <div className="mt-4 rounded-lg border border-rose/30 bg-rose/8 px-3 py-2 text-sm text-rose">Sign-in failed: {err.replace(/_/g, " ")}</div>}

          <a href={cfg.data?.microsoft_configured ? "/api/auth/login" : undefined} aria-disabled={!cfg.data?.microsoft_configured}
            className={clsx("mt-6 flex items-center justify-center gap-3 rounded-full px-4 py-3 text-sm font-semibold transition",
              cfg.data?.microsoft_configured ? "bg-ink text-canvas hover:bg-ink/85" : "bg-raised text-faint cursor-not-allowed")}>
            <MsLogo /> Sign in with Microsoft
          </a>
          <Link to="/welcome" className="mt-3 flex items-center justify-center gap-2 rounded-full border border-line-strong/70 px-4 py-3 text-sm font-semibold hover:bg-raised transition">
            <Sparkles size={15} className="text-lav" />New here? Get started
          </Link>
          {cfg.data && !cfg.data.microsoft_configured && (
            <p className="mt-2 flex items-start gap-2 text-xs text-faint"><KeyRound size={13} className="mt-0.5 shrink-0" />
              Microsoft Entra ID is not configured on this server. An administrator must register the app and set the tenant, client ID and secret — see the Microsoft integration guide.</p>)}

          {cfg.data?.demo_mode && (
            <div className="mt-10">
              <div className="flex items-center gap-2"><div className="hairline flex-1" /><Badge tone="amber" icon={<FlaskConical size={11} />}>Demonstration environment</Badge><div className="hairline flex-1" /></div>
              <p className="mt-3 text-xs text-muted leading-relaxed">Explore NexSight as a fictional staff member of the simulated “NexSight Institute of Technology”.
                You are choosing a <strong className="text-ink">person</strong>, not a role: each identity carries simulated Entra ID claims (app roles and group memberships)
                that run through the same role-resolution pipeline as real sign-ins. All data is synthetic.</p>
              <div className="mt-4 grid gap-2 max-h-[44vh] overflow-y-auto pr-1">
                {personas.isLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}
                {personas.data?.map((p) => (
                  <button key={p.id} onClick={() => demoLogin(p.id)} disabled={busy !== null}
                    className="tile group flex items-center gap-3 px-3 py-2.5 text-left hover:border-lav/50 hover:bg-raised transition">
                    <Avatar name={p.name} size={34} tone={p.claims.app_roles.length || p.claims.group_count ? "lav" : "neutral"} />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold truncate">{p.name}</div>
                      <div className="text-xs text-muted truncate">{p.title}</div>
                    </div>
                    <div className="hidden sm:flex flex-col items-end gap-0.5 text-2xs text-faint">
                      <span>{p.claims.app_roles.length ? `app role: ${p.claims.app_roles[0].replace("NexSight.", "")}` : "no app role"}</span>
                      <span className="inline-flex items-center gap-1"><Users size={10} />{p.claims.group_count} group{p.claims.group_count === 1 ? "" : "s"}</span>
                    </div>
                    <ArrowRight size={15} className={clsx("text-faint group-hover:text-lav transition", busy === p.id && "animate-pulse")} />
                  </button>))}
              </div>
            </div>)}
        </div>
      </div>
      </div>
    </div>
  );
}

export function MsLogo() {
  return <svg width="18" height="18" viewBox="0 0 21 21" aria-hidden><rect x="1" y="1" width="9" height="9" fill="#f25022" /><rect x="11" y="1" width="9" height="9" fill="#7fba00" /><rect x="1" y="11" width="9" height="9" fill="#00a4ef" /><rect x="11" y="11" width="9" height="9" fill="#ffb900" /></svg>;
}
