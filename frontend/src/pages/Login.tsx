import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FlaskConical, ShieldCheck, Lock, KeyRound, Users } from "lucide-react";
import clsx from "clsx";
import { api, setCsrf } from "../lib/api";
import { Logo } from "../components/Layout";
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
    <div className="min-h-full grid lg:grid-cols-[1.05fr_1fr]">
      {/* brand side */}
      <div className="relative hidden lg:flex flex-col justify-between overflow-hidden border-r border-line bg-sunken p-12">
        <div className="absolute inset-0 grid-bg opacity-60" />
        <svg className="absolute -right-24 top-1/2 -translate-y-1/2 opacity-70" width="620" height="620" viewBox="0 0 620 620" aria-hidden>
          {[0, 1, 2, 3, 4].map((i) => <circle key={i} cx="310" cy="310" r={70 + i * 56} fill="none" stroke="rgb(var(--line-strong))" strokeDasharray={i % 2 ? "2 7" : "none"} />)}
          {[[310, 254, "lav"], [436, 360, "cyan"], [214, 410, "amber"], [380, 190, "azure"], [170, 260, "mint"]].map(([x, y, c], i) => (
            <g key={i}><line x1="310" y1="310" x2={x as number} y2={y as number} stroke="rgb(var(--line-strong))" />
              <circle cx={x as number} cy={y as number} r="6" fill={`rgb(var(--${c}))`} /></g>))}
          <circle cx="310" cy="310" r="16" fill="rgb(var(--lav))" />
        </svg>
        <div className="relative flex items-center gap-3"><Logo size={36} /><span className="font-display font-extrabold tracking-[0.2em]">NEXORA</span></div>
        <div className="relative max-w-md">
          <div className="eyebrow mb-4">Institutional intelligence for Microsoft Teams</div>
          <h1 className="text-4xl font-bold leading-[1.1]">The right information reaches the right authority.</h1>
          <p className="mt-4 text-muted leading-relaxed">NEXORA turns authorised Teams conversations into structured, evidence-backed insight —
            shaped by who you are, what you are responsible for, and what Microsoft authorises you to see.</p>
          <ul className="mt-8 space-y-3 text-sm text-muted">
            <li className="flex gap-3"><ShieldCheck size={18} className="text-mint shrink-0" />Access is the intersection of your Microsoft permissions, verified role, department assignments and institutional policy.</li>
            <li className="flex gap-3"><Lock size={18} className="text-cyan shrink-0" />Patterns are flagged for human judgement. NEXORA never accuses, disciplines or messages on anyone's behalf.</li>
          </ul>
        </div>
        <div className="relative text-2xs text-faint">Every access to sensitive information is audited.</div>
      </div>

      {/* sign-in side */}
      <div className="flex items-center justify-center p-6 md:p-12">
        <div className="w-full max-w-[460px]">
          <div className="lg:hidden mb-8 flex items-center gap-3"><Logo size={34} /><span className="font-display font-extrabold tracking-[0.2em]">NEXORA</span></div>
          <h2 className="text-2xl font-bold">Sign in</h2>
          <p className="mt-1 text-sm text-muted">Use your institutional Microsoft account.</p>
          {err && <div className="mt-4 rounded-lg border border-rose/30 bg-rose/8 px-3 py-2 text-sm text-rose">Sign-in failed: {err.replace(/_/g, " ")}</div>}

          <a href={cfg.data?.microsoft_configured ? "/api/auth/login" : undefined} aria-disabled={!cfg.data?.microsoft_configured}
            className={clsx("mt-6 flex items-center justify-center gap-3 rounded-xl border px-4 py-3 text-sm font-semibold transition",
              cfg.data?.microsoft_configured ? "border-line-strong bg-surface hover:bg-raised text-ink" : "border-line bg-raised/60 text-faint cursor-not-allowed")}>
            <MsLogo /> Sign in with Microsoft
          </a>
          {cfg.data && !cfg.data.microsoft_configured && (
            <p className="mt-2 flex items-start gap-2 text-xs text-faint"><KeyRound size={13} className="mt-0.5 shrink-0" />
              Microsoft Entra ID is not configured on this server. An administrator must register the app and set the tenant, client ID and secret — see the Microsoft integration guide.</p>)}

          {cfg.data?.demo_mode && (
            <div className="mt-10">
              <div className="flex items-center gap-2"><div className="hairline flex-1" /><Badge tone="amber" icon={<FlaskConical size={11} />}>Demonstration environment</Badge><div className="hairline flex-1" /></div>
              <p className="mt-3 text-xs text-muted leading-relaxed">Explore NEXORA as a fictional staff member of the simulated “Nexora Institute of Technology”.
                You are choosing a <strong className="text-ink">person</strong>, not a role: each identity carries simulated Entra ID claims (app roles and group memberships)
                that run through the same role-resolution pipeline as real sign-ins. All data is synthetic.</p>
              <div className="mt-4 grid gap-2 max-h-[46vh] overflow-y-auto pr-1">
                {personas.isLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}
                {personas.data?.map((p) => (
                  <button key={p.id} onClick={() => demoLogin(p.id)} disabled={busy !== null}
                    className="group flex items-center gap-3 rounded-xl border border-line bg-surface px-3 py-2.5 text-left hover:border-lav/50 hover:bg-raised transition">
                    <Avatar name={p.name} size={34} tone={p.claims.app_roles.length || p.claims.group_count ? "lav" : "neutral"} />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold truncate">{p.name}</div>
                      <div className="text-xs text-muted truncate">{p.title}</div>
                    </div>
                    <div className="hidden sm:flex flex-col items-end gap-0.5 text-2xs text-faint">
                      <span>{p.claims.app_roles.length ? `app role: ${p.claims.app_roles[0].replace("Nexora.", "")}` : "no app role"}</span>
                      <span className="inline-flex items-center gap-1"><Users size={10} />{p.claims.group_count} group{p.claims.group_count === 1 ? "" : "s"}</span>
                    </div>
                    <ArrowRight size={15} className={clsx("text-faint group-hover:text-lav transition", busy === p.id && "animate-pulse")} />
                  </button>))}
              </div>
            </div>)}
        </div>
      </div>
    </div>
  );
}

function MsLogo() {
  return <svg width="18" height="18" viewBox="0 0 21 21" aria-hidden><rect x="1" y="1" width="9" height="9" fill="#f25022" /><rect x="11" y="1" width="9" height="9" fill="#7fba00" /><rect x="1" y="11" width="9" height="9" fill="#00a4ef" /><rect x="11" y="11" width="9" height="9" fill="#ffb900" /></svg>;
}
