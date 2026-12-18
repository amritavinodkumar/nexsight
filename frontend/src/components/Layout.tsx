import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { LayoutDashboard, Activity, MessagesSquare, HelpCircle, Radar, KanbanSquare, Building2, ShieldAlert, Sparkles,
  FileText, Bell, Settings, Wrench, Search, Sun, Moon, LogOut, FlaskConical, Command, ChevronRight, Radio } from "lucide-react";
import { api, qs } from "../lib/api";
import { useApp, useMe } from "../lib/app";
import { Avatar, Badge, Drawer, Skeleton } from "./ui";
import { AssistantPanel } from "../pages/Assistant";
import { DrillPanel } from "./Drill";

const ICONS: Record<string, typeof LayoutDashboard> = {
  overview: LayoutDashboard, pulse: Activity, conversations: MessagesSquare, queries: HelpCircle, signals: Radar,
  issues: KanbanSquare, departments: Building2, security: ShieldAlert, assistant: Sparkles, reports: FileText,
  notifications: Bell, settings: Settings, admin: Wrench,
};
const GROUPS: { label: string; keys: string[] }[] = [
  { label: "Intelligence", keys: ["overview", "pulse", "signals", "departments"] },
  { label: "Action", keys: ["queries", "issues", "conversations", "security"] },
  { label: "Workspace", keys: ["assistant", "reports", "notifications"] },
  { label: "System", keys: ["admin", "settings"] },
];
const LENS: Record<string, string> = {
  institution: "Institution lens", division: "Division lens", department: "Department lens", teacher: "Faculty workspace",
  welfare: "Welfare desk", operations: "Operations desk", it: "Platform administration", unverified: "Awaiting verification",
};

export function Layout({ children }: { children: ReactNode }) {
  const { data: me } = useMe();
  const { theme, toggleTheme, days, setDays, assistantOpen, setAssistantOpen, drill, setDrill } = useApp();
  const [palette, setPalette] = useState(false);
  const nav = useNavigate();
  const qc = useQueryClient();
  const loc = useLocation();
  const notif = useQuery({ queryKey: ["notif-count"], queryFn: () => api.get<{ unread: number }>("/api/notifications?unread=true"),
    refetchInterval: 45_000, enabled: !!me });
  const health = useQuery({ queryKey: ["dash-mode"], queryFn: () => api.get<{ data_mode: { label: string } }>("/api/dashboard?days=7"),
    enabled: !!me && me.experience !== "unverified", staleTime: 300_000 });

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(true); }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j" && me?.nav.some((n) => n.key === "assistant")) { e.preventDefault(); setAssistantOpen(!assistantOpen); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [assistantOpen, me, setAssistantOpen]);

  if (!me) return null;
  const navKeys = new Set(me.nav.map((n) => n.key));
  const mode = health.data?.data_mode.label;
  const scopeText = me.scope.insight_scope === "institution" ? "All departments"
    : me.departments.filter((d) => ["head", "coordinator"].includes(d.relation)).map((d) => d.code).join(" · ")
      || (me.divisions.length ? me.divisions.map((d) => d.name).join(", ") : me.teaching.length ? `${me.teaching.length} teaching assignment${me.teaching.length > 1 ? "s" : ""}` : "Personal scope");

  const logout = async () => { await api.post("/api/auth/logout"); qc.clear(); nav("/login"); };

  return (
    <div className="flex h-full">
      {/* ---------------------------------------------------------------- sidebar */}
      <aside className="hidden md:flex w-[248px] shrink-0 flex-col border-r border-line bg-sunken/40">
        <div className="flex items-center gap-2.5 px-5 h-16">
          <Logo />
          <div className="leading-none"><div className="font-display font-extrabold tracking-[0.18em] text-[15px]">NEXORA</div>
            <div className="text-2xs text-faint mt-1">Institutional intelligence</div></div>
        </div>
        {/* identity lens */}
        <div className="mx-3 mb-3 rounded-xl border border-line bg-surface p-3">
          <div className="flex items-center gap-2.5">
            <Avatar name={me.user.name} size={32} />
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold">{me.user.name}</div>
              <div className="truncate text-2xs text-muted">{me.primary_role ?? "No role resolved"}</div>
            </div>
          </div>
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg bg-raised px-2 py-1.5">
            <span className="text-2xs font-semibold text-lav">{LENS[me.experience]}</span>
            <span className="truncate text-2xs text-muted" title={scopeText}>{scopeText}</span>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4" aria-label="Main">
          {GROUPS.map((g) => {
            const items = me.nav.filter((n) => g.keys.includes(n.key));
            if (!items.length) return null;
            return (
              <div key={g.label} className="mb-3">
                <div className="eyebrow px-2 mb-1.5 mt-2">{g.label}</div>
                {items.map((n) => {
                  const Icon = ICONS[n.key] ?? LayoutDashboard;
                  if (n.key === "assistant") return (
                    <button key={n.key} onClick={() => setAssistantOpen(true)}
                      className="group w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-muted hover:text-ink hover:bg-raised">
                      <Icon size={16} className="text-lav" /><span>{n.label}</span>
                      <kbd className="ml-auto text-2xs text-faint font-mono">⌘J</kbd>
                    </button>);
                  return (
                    <NavLink key={n.key} to={n.path} end={n.path === "/"}
                      className={({ isActive }) => clsx("relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors",
                        isActive ? "bg-surface text-ink font-semibold shadow-sm border border-line" : "text-muted hover:text-ink hover:bg-raised border border-transparent")}>
                      {({ isActive }) => (<>
                        {isActive && <span className="absolute -left-3 top-2 bottom-2 w-[3px] rounded-r bg-lav" />}
                        <Icon size={16} className={isActive ? "text-lav" : ""} /><span>{n.label}</span>
                        {n.key === "notifications" && !!notif.data?.unread && <span className="ml-auto rounded-full bg-lav/15 px-1.5 text-2xs font-bold text-lav tabular">{notif.data.unread}</span>}
                      </>)}
                    </NavLink>);
                })}
              </div>);
          })}
        </nav>
        <div className="border-t border-line p-3 flex items-center gap-1">
          <button className="btn-ghost !px-2" onClick={toggleTheme} aria-label="Toggle theme" title="Toggle light/dark">
            {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}</button>
          <span className="text-2xs text-faint truncate flex-1">{me.auth_method === "demo" ? "Demo identity" : "Microsoft Entra ID"}</span>
          <button className="btn-ghost !px-2" onClick={logout} aria-label="Sign out" title="Sign out"><LogOut size={15} /></button>
        </div>
      </aside>

      {/* ---------------------------------------------------------------- main */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 shrink-0 flex items-center gap-3 border-b border-line px-4 md:px-6 bg-canvas/80 backdrop-blur sticky top-0 z-30">
          <div className="md:hidden"><Logo /></div>
          <button onClick={() => setPalette(true)} aria-label="Search" className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-faint hover:border-line-strong sm:w-full sm:max-w-sm">
            <Search size={15} /><span className="hidden sm:inline truncate">Search signals, issues, messages…</span>
            <kbd className="ml-auto hidden sm:inline-flex items-center gap-0.5 rounded border border-line px-1.5 text-2xs font-mono"><Command size={10} />K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-2">
            {mode === "demonstration" && <Badge tone="amber" icon={<FlaskConical size={11} />} className="hidden sm:inline-flex">Demonstration data</Badge>}
            {mode === "demonstration" && <Badge tone="amber" icon={<FlaskConical size={11} />} className="sm:hidden">Demo</Badge>}
            {mode === "live" && <Badge tone="mint" icon={<Radio size={11} className="animate-pulseDot" />}>Live · Microsoft Teams</Badge>}
            {mode === "mixed" && <Badge tone="amber">Live + demonstration</Badge>}
            {["/", "/pulse", "/departments"].some((p) => loc.pathname === p || loc.pathname.startsWith("/departments")) && (
              <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Time period"
                className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs font-medium text-ink">
                <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
              </select>)}
            {navKeys.has("notifications") && (
              <NavLink to="/notifications" className="relative btn-ghost !p-2" aria-label="Notifications">
                <Bell size={17} />{!!notif.data?.unread && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-rose ring-2 ring-canvas" />}
              </NavLink>)}
            {navKeys.has("assistant") && (
              <button onClick={() => setAssistantOpen(true)} className="btn-primary !py-1.5"><Sparkles size={15} /><span className="hidden sm:inline">Ask NEXORA</span></button>)}
          </div>
        </header>
        <MobileNav />
        <main className="flex-1 overflow-y-auto">
          <div key={loc.pathname} className="mx-auto max-w-[1440px] px-4 md:px-8 py-7">{children}</div>
        </main>
      </div>

      <Drawer open={assistantOpen} onClose={() => setAssistantOpen(false)} width={560}
        title={<span className="inline-flex items-center gap-2"><Sparkles size={16} className="text-lav" />NEXORA AI</span>}
        subtitle="Answers only from records you are authorised to access">
        <AssistantPanel compact />
      </Drawer>
      <Drawer open={!!drill} onClose={() => setDrill(null)} title={drill?.title ?? ""} subtitle="Underlying records · filtered by your access scope" width={600}>
        {drill && <DrillPanel spec={drill} />}
      </Drawer>
      {palette && <Palette onClose={() => setPalette(false)} />}
    </div>
  );
}

function MobileNav() {
  const { data: me } = useMe();
  if (!me) return null;
  return (
    <nav className="md:hidden flex gap-1 overflow-x-auto border-b border-line px-3 py-2" aria-label="Main mobile">
      {me.nav.filter((n) => n.key !== "assistant").map((n) => (
        <NavLink key={n.key} to={n.path} end={n.path === "/"} className={({ isActive }) => clsx("whitespace-nowrap rounded-md px-2.5 py-1 text-xs",
          isActive ? "bg-surface border border-line text-ink font-semibold" : "text-muted")}>{n.label}</NavLink>))}
    </nav>
  );
}

export function Logo({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="9" fill="rgb(var(--raised))" stroke="rgb(var(--line-strong))" />
      <path d="M8.5 23V9.5l7.5 8.5 7.5-8.5V23" fill="none" stroke="rgb(var(--lav))" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16" cy="18" r="2.3" fill="rgb(var(--cyan))" />
    </svg>
  );
}

interface Hit { type: string; id: number; title: string; subtitle?: string; path: string }
function Palette({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const nav = useNavigate();
  const { data: me } = useMe();
  const { askAssistant } = useApp();
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); }, []);
  const res = useQuery({ queryKey: ["search", q], queryFn: () => api.get<Hit[]>(`/api/search${qs({ q })}`), enabled: q.length >= 2 });
  const pages = useMemo(() => (me?.nav ?? []).filter((n) => n.label.toLowerCase().includes(q.toLowerCase()))
    .map((n) => ({ type: "page", id: 0, title: n.label, path: n.path })), [me, q]);
  const items: (Hit & { ask?: boolean })[] = [
    ...(q.length > 3 && me?.nav.some((n) => n.key === "assistant") ? [{ type: "ask", id: -1, title: `Ask NEXORA AI: “${q}”`, path: "", ask: true }] : []),
    ...pages, ...(res.data ?? [])];
  const go = (it: (typeof items)[number]) => { onClose(); if (it.ask) askAssistant(q); else nav(it.path); };
  return (
    <div className="fixed inset-0 z-[60] flex items-start justify-center pt-[12vh] px-4" onKeyDown={(e) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, items.length - 1)); }
      if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
      if (e.key === "Enter" && items[sel]) go(items[sel]);
    }}>
      <div className="absolute inset-0 bg-canvas/70 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-xl panel shadow-pop overflow-hidden animate-rise" role="dialog" aria-label="Search">
        <div className="flex items-center gap-2 border-b border-line px-4">
          <Search size={16} className="text-faint" />
          <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setSel(0); }} placeholder="Search or ask…"
            className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-faint" aria-label="Search query" />
        </div>
        <ul className="max-h-[50vh] overflow-y-auto p-2" role="listbox">
          {res.isFetching && <li className="p-2"><Skeleton className="h-6" /></li>}
          {items.map((it, i) => (
            <li key={`${it.type}-${it.id}-${i}`} role="option" aria-selected={i === sel}>
              <button onMouseEnter={() => setSel(i)} onClick={() => go(it)}
                className={clsx("w-full flex items-center gap-3 rounded-lg px-3 py-2 text-left text-sm", i === sel ? "bg-raised" : "")}>
                <span className="w-20 shrink-0 text-2xs uppercase tracking-wider text-faint">{it.type}</span>
                <span className="truncate text-ink">{it.title}</span>
                {it.subtitle && <span className="truncate text-xs text-faint">{it.subtitle}</span>}
                <ChevronRight size={14} className="ml-auto text-faint shrink-0" />
              </button>
            </li>))}
          {q.length >= 2 && !res.isFetching && !items.length && <li className="p-4 text-sm text-muted">No results in your authorised scope.</li>}
          {q.length < 2 && <li className="p-3 text-xs text-faint">Type to search. Results only include records you are authorised to see.</li>}
        </ul>
      </div>
    </div>
  );
}
