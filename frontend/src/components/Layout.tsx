import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { LayoutDashboard, Activity, MessagesSquare, HelpCircle, Radar, KanbanSquare, Building2, ShieldAlert, Sparkles,
  FileText, Bell, Settings, Wrench, Search, Sun, Moon, LogOut, FlaskConical, Command, ChevronRight, ChevronDown, Radio,
  MoreVertical, CalendarDays, X, PlugZap } from "lucide-react";
import { api, qs } from "../lib/api";
import { useApp, useMe } from "../lib/app";
import { Avatar, Drawer, Skeleton } from "./ui";
import { AssistantPanel } from "../pages/Assistant";
import { DrillPanel } from "./Drill";
import { Backdrop } from "./Backdrop";

const ICONS: Record<string, typeof LayoutDashboard> = {
  overview: LayoutDashboard, pulse: Activity, conversations: MessagesSquare, queries: HelpCircle, signals: Radar,
  issues: KanbanSquare, departments: Building2, security: ShieldAlert, assistant: Sparkles, reports: FileText,
  notifications: Bell, settings: Settings, admin: Wrench, teams: PlugZap,
};
const GROUPS: { label: string; keys: string[] }[] = [
  { label: "Intelligence", keys: ["overview", "pulse", "signals", "departments"] },
  { label: "Action", keys: ["queries", "issues", "conversations", "security"] },
  { label: "Workspace", keys: ["assistant", "teams", "reports", "notifications"] },
  { label: "System", keys: ["admin", "settings"] },
];
const LENS: Record<string, string> = {
  institution: "Institution lens", division: "Division lens", department: "Department lens", teacher: "Faculty workspace",
  welfare: "Welfare desk", operations: "Operations desk", it: "Platform administration", unverified: "Awaiting verification", personal: "Your Teams",
};
/** Which destinations earn a pill in the top bar, in priority order; the rest live under "More". */
const PILL_PRIORITY = ["queries", "signals", "issues", "security", "pulse", "admin", "departments", "conversations", "reports"];
const SHELL_KEYS = new Set(["assistant", "notifications", "settings"]);
const PERIOD_PAGES = ["/", "/pulse", "/departments"];
export function Layout({ children }: { children: ReactNode }) {
  const { data: me } = useMe();
  const { theme, toggleTheme, days, setDays, assistantOpen, setAssistantOpen, drill, setDrill } = useApp();
  const [palette, setPalette] = useState(false);
  const [menu, setMenu] = useState(false);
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
  useEffect(() => { setMenu(false); }, [loc.pathname]);

  if (!me) return null;
  const navKeys = new Set(me.nav.map((n) => n.key));
  const mode = health.data?.data_mode.label;
  const scopeText = scopeLabel(me);
  const logout = async () => { await api.post("/api/auth/logout"); qc.clear(); nav("/login"); };

  const routed = me.nav.filter((n) => !SHELL_KEYS.has(n.key));
  const home = routed.find((n) => n.key === "overview");
  const pills = [...(home ? [{ ...home, label: "Dashboard" }] : []),
    ...PILL_PRIORITY.map((k) => routed.find((n) => n.key === k)).filter((n): n is NonNullable<typeof n> => !!n).slice(0, 3)];
  const more = routed.filter((n) => !pills.some((p) => p.key === n.key));
  const showPeriod = PERIOD_PAGES.some((p) => loc.pathname === p) || loc.pathname.startsWith("/departments");
  const today = new Date().toLocaleDateString(undefined, { month: "short", day: "numeric" });

  return (
    <div className="relative min-h-full">
      <Backdrop />
      <header className="relative z-30 mx-auto flex max-w-[1440px] items-center gap-2 px-4 pt-5 md:px-8">
        {/* left cluster */}
        <button onClick={() => setMenu(true)} className="icon-btn bg-ink text-canvas hover:bg-ink/85" aria-label="Open menu"><MoreVertical size={18} /></button>
        <div className="glass hidden sm:flex h-10 items-center gap-2 rounded-full pl-3.5 pr-1.5 text-sm">
          <CalendarDays size={15} className="text-muted" /><span className="whitespace-nowrap font-medium">{today}</span>
          {showPeriod && (
            <span className="relative ml-1">
              <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Time period"
                className="appearance-none rounded-full bg-raised py-1 pl-3 pr-7 text-xs font-semibold text-ink outline-none">
                <option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option>
              </select>
              <ChevronDown size={12} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
            </span>)}
          {!showPeriod && <span className="pr-2" />}
        </div>
        <ModePill mode={mode} />

        {/* centre search */}
        <button onClick={() => setPalette(true)} aria-label="Search"
          className="glass mx-auto hidden lg:flex h-10 w-full max-w-[300px] items-center gap-2 rounded-full pl-4 pr-1.5 text-sm text-faint hover:text-muted">
          <Search size={15} /><span className="truncate">Search or ask…</span>
          <kbd className="ml-auto inline-flex items-center gap-0.5 rounded-full bg-raised px-2.5 py-1 text-2xs font-mono text-muted"><Command size={10} />K</kbd>
        </button>

        {/* right cluster */}
        <div className="ml-auto lg:ml-0 flex items-center gap-1.5">
          <nav className="hidden xl:flex items-center gap-1.5" aria-label="Main">
            {pills.map((n) => (
              <NavLink key={n.key} to={n.path} end={n.path === "/"}
                className={({ isActive }) => clsx("h-10 inline-flex items-center whitespace-nowrap rounded-full px-4 text-sm font-medium transition-colors",
                  isActive ? "bg-ink text-canvas" : "glass text-ink hover:bg-raised")}>{n.label}</NavLink>))}
            {!!more.length && <MoreMenu items={more} />}
          </nav>
          <button onClick={() => setPalette(true)} className="glass icon-btn lg:hidden" aria-label="Search"><Search size={16} /></button>
          {navKeys.has("notifications") && (
            <NavLink to="/notifications" className={({ isActive }) => clsx("relative icon-btn", isActive ? "bg-ink text-canvas" : "glass")} aria-label="Notifications">
              <Bell size={16} />{!!notif.data?.unread && <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-rose ring-2 ring-surface" />}
            </NavLink>)}
          {navKeys.has("assistant") && (
            <button onClick={() => setAssistantOpen(true)} className="icon-btn bg-lav text-on-accent hover:bg-lav/90" aria-label="Ask NexSight AI" title="Ask NexSight AI (⌘J)">
              <Sparkles size={16} /></button>)}
          <AccountMenu me={me} theme={theme} toggleTheme={toggleTheme} logout={logout} scopeText={scopeText} />
        </div>
      </header>

      <main key={loc.pathname} className="relative mx-auto max-w-[1440px] px-4 pb-14 pt-8 md:px-8">{children}</main>

      <MenuSheet open={menu} onClose={() => setMenu(false)} me={me} scopeText={scopeText} unread={notif.data?.unread ?? 0}
        openAssistant={() => { setMenu(false); setAssistantOpen(true); }} />
      <Drawer open={assistantOpen} onClose={() => setAssistantOpen(false)} width={560}
        title={<span className="inline-flex items-center gap-2"><Sparkles size={16} className="text-lav" />NexSight AI</span>}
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

type MeT = NonNullable<ReturnType<typeof useMe>["data"]>;
function scopeLabel(me: MeT) {
  return me.scope.insight_scope === "institution" ? "All departments"
    : me.departments.filter((d) => ["head", "coordinator"].includes(d.relation)).map((d) => d.code).join(" · ")
      || (me.divisions.length ? me.divisions.map((d) => d.name).join(", ") : me.teaching.length ? `${me.teaching.length} teaching assignment${me.teaching.length > 1 ? "s" : ""}` : "Personal scope");
}

/** Data provenance is always visible: demonstration data can never be mistaken for synchronised Teams data. */
function ModePill({ mode }: { mode?: string }) {
  if (!mode) return null;
  const demo = mode === "demonstration";
  return (<>
    <span className={clsx("md:hidden inline-flex h-8 items-center gap-1 rounded-full px-2.5 text-2xs font-semibold text-on-accent", demo || mode === "mixed" ? "bg-amber" : "bg-mint")}
      title={demo ? "Demonstration data" : "Live Microsoft Teams data"}>
      {demo ? <FlaskConical size={11} /> : <Radio size={11} />}{demo ? "Demo" : mode === "mixed" ? "Mixed" : "Live"}</span>
    <div className="glass hidden md:flex h-10 items-center gap-2 rounded-full pl-3.5 pr-1.5 text-sm" title={demo ? "All figures are generated from simulated records" : "Figures come from synchronised Microsoft Teams data"}>
      <span className="text-muted">Data</span>
      <span className="h-4 w-px bg-line-strong" />
      <span className={clsx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-on-accent", demo || mode === "mixed" ? "bg-amber" : "bg-mint")}>
        {demo ? <FlaskConical size={12} /> : <Radio size={12} className="animate-pulseDot" />}
        {demo ? "Demonstration" : mode === "mixed" ? "Live + demo" : "Live · Teams"}
      </span>
    </div>
  </>);
}

function useOutside(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) close(); };
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("mousedown", h); window.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); window.removeEventListener("keydown", k); };
  }, [open, close]);
  return ref;
}

function MoreMenu({ items }: { items: MeT["nav"] }) {
  const [open, setOpen] = useState(false);
  const ref = useOutside(open, () => setOpen(false));
  const loc = useLocation();
  const active = items.some((n) => loc.pathname.startsWith(n.path));
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} aria-expanded={open}
        className={clsx("h-10 inline-flex items-center gap-1 rounded-full px-4 text-sm font-medium", active ? "bg-ink text-canvas" : "glass text-ink hover:bg-raised")}>
        More <ChevronDown size={14} /></button>
      {open && (
        <div className="panel absolute right-0 mt-2 w-56 p-1.5 shadow-pop animate-rise">
          {items.map((n) => { const Icon = ICONS[n.key] ?? LayoutDashboard; return (
            <NavLink key={n.key} to={n.path} onClick={() => setOpen(false)}
              className={({ isActive }) => clsx("flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm", isActive ? "bg-raised font-semibold" : "text-muted hover:bg-raised hover:text-ink")}>
              <Icon size={15} />{n.label}</NavLink>); })}
        </div>)}
    </div>
  );
}

function AccountMenu({ me, theme, toggleTheme, logout, scopeText }: { me: MeT; theme: string; toggleTheme: () => void; logout: () => void; scopeText: string }) {
  const [open, setOpen] = useState(false);
  const ref = useOutside(open, () => setOpen(false));
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} aria-label="Account" aria-expanded={open} className="rounded-full ring-2 ring-transparent hover:ring-line-strong transition">
        <Avatar name={me.user.name} size={40} tone="lav" />
      </button>
      {open && (
        <div className="panel absolute right-0 mt-2 w-72 p-2 shadow-pop animate-rise">
          <div className="flex items-center gap-3 p-2.5">
            <Avatar name={me.user.name} size={38} />
            <div className="min-w-0"><div className="truncate text-sm font-semibold">{me.user.name}</div>
              <div className="truncate text-xs text-muted">{me.primary_role ?? "No role resolved"}</div></div>
          </div>
          <div className="tile mx-1 mb-1 px-3 py-2 text-xs">
            <div className="font-semibold text-lav">{LENS[me.experience]}</div>
            <div className="mt-0.5 text-muted truncate" title={scopeText}>{scopeText}</div>
            <div className="mt-1 text-faint">{me.auth_method === "demo" ? "Demo identity · simulated claims" : "Signed in with Microsoft Entra ID"}</div>
          </div>
          <button onClick={toggleTheme} className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-muted hover:bg-raised hover:text-ink">
            {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}{theme === "dark" ? "Light mode" : "Dark mode"}</button>
          <Link to="/settings" onClick={() => setOpen(false)} className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-muted hover:bg-raised hover:text-ink">
            <Settings size={15} />Settings & access</Link>
          <button onClick={logout} className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-muted hover:bg-raised hover:text-rose">
            <LogOut size={15} />Sign out</button>
        </div>)}
    </div>
  );
}

function MenuSheet({ open, onClose, me, scopeText, unread, openAssistant }: {
  open: boolean; onClose: () => void; me: MeT; scopeText: string; unread: number; openAssistant: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-[2px]" onClick={onClose} />
      <aside role="dialog" aria-modal aria-label="Menu" className="panel absolute left-3 top-3 bottom-3 w-[300px] max-w-[calc(100%-24px)] flex flex-col shadow-pop animate-rise !rounded-[26px]">
        <div className="flex items-center gap-3 px-5 pt-5">
          <Logo />
          <div className="leading-none"><div className="font-display text-[17px] font-bold tracking-tight">NexSight</div>
            <div className="mt-1 text-2xs text-faint">Institutional intelligence</div></div>
          <button onClick={onClose} className="icon-btn !h-8 !w-8 ml-auto hover:bg-raised" aria-label="Close menu"><X size={16} /></button>
        </div>
        <div className="tile mx-4 mt-4 p-3">
          <div className="flex items-center gap-2.5">
            <Avatar name={me.user.name} size={34} />
            <div className="min-w-0"><div className="truncate text-sm font-semibold">{me.user.name}</div>
              <div className="truncate text-2xs text-muted">{me.primary_role ?? "No role resolved"}</div></div>
          </div>
          <div className="mt-2.5 flex items-center justify-between gap-2 text-2xs">
            <span className="rounded-full bg-lav px-2 py-0.5 font-semibold text-on-accent">{LENS[me.experience]}</span>
            <span className="truncate text-muted" title={scopeText}>{scopeText}</span>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-3" aria-label="All sections">
          {GROUPS.map((g) => {
            const items = me.nav.filter((n) => g.keys.includes(n.key));
            if (!items.length) return null;
            return (
              <div key={g.label} className="mb-2">
                <div className="px-3 pb-1 pt-2 text-2xs font-semibold uppercase tracking-[0.12em] text-faint">{g.label}</div>
                {items.map((n) => {
                  const Icon = ICONS[n.key] ?? LayoutDashboard;
                  if (n.key === "assistant") return (
                    <button key={n.key} onClick={openAssistant} className="w-full flex items-center gap-3 rounded-full px-3 py-2 text-sm text-muted hover:bg-raised hover:text-ink">
                      <Icon size={16} className="text-lav" />{n.label}<kbd className="ml-auto font-mono text-2xs text-faint">⌘J</kbd></button>);
                  return (
                    <NavLink key={n.key} to={n.path} end={n.path === "/"}
                      className={({ isActive }) => clsx("flex items-center gap-3 rounded-full px-3 py-2 text-sm transition-colors",
                        isActive ? "bg-ink text-canvas font-medium" : "text-muted hover:bg-raised hover:text-ink")}>
                      <Icon size={16} />{n.key === "overview" ? "Dashboard" : n.label}
                      {n.key === "notifications" && !!unread && <span className="ml-auto rounded-full bg-rose px-1.5 text-2xs font-bold text-on-accent tabular">{unread}</span>}
                    </NavLink>);
                })}
              </div>);
          })}
        </nav>
        <div className="px-5 pb-5 text-2xs text-faint">Every view is filtered by your verified role, assignments and Microsoft permissions.</div>
      </aside>
    </div>
  );
}

export function Logo({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 36 36" aria-hidden>
      <circle cx="18" cy="18" r="18" fill="rgb(var(--ink))" />
      <path d="M11 24.5V11.5l7 8 7-8v13" fill="none" stroke="rgb(var(--canvas))" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="18" cy="20.5" r="2.4" fill="rgb(var(--amber))" />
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
    ...(q.length > 3 && me?.nav.some((n) => n.key === "assistant") ? [{ type: "ask", id: -1, title: `Ask NexSight AI: “${q}”`, path: "", ask: true }] : []),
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
      <div className="relative w-full max-w-xl panel shadow-pop overflow-hidden animate-rise !bg-surface" role="dialog" aria-label="Search">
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
                className={clsx("w-full flex items-center gap-3 rounded-xl px-3 py-2 text-left text-sm", i === sel ? "bg-raised" : "")}>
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
