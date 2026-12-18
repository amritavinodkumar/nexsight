import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQuery, type UseQueryOptions } from "@tanstack/react-query";
import { api, setCsrf } from "./api";
import type { Me } from "./types";

interface AppState {
  days: number; setDays: (d: number) => void;
  theme: "dark" | "light"; toggleTheme: () => void;
  assistantOpen: boolean; setAssistantOpen: (v: boolean) => void;
  assistantSeed: string | null; askAssistant: (q: string) => void;
  drill: DrillSpec | null; setDrill: (d: DrillSpec | null) => void;
}
export interface DrillSpec { title: string; kind: "concerns" | "queries" | "issues"; params: Record<string, string | number | undefined> }

const Ctx = createContext<AppState>(null as unknown as AppState);
export const useApp = () => useContext(Ctx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [days, setDays] = useState(() => Number(localStorage.getItem("nexsight-days") || 30));
  const [theme, setTheme] = useState<"dark" | "light">(() => (localStorage.getItem("nexsight-theme") as "dark" | "light") || "dark");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantSeed, setSeed] = useState<string | null>(null);
  const [drill, setDrill] = useState<DrillSpec | null>(null);
  useEffect(() => {
    document.documentElement.classList.remove("dark", "light");
    document.documentElement.classList.add(theme);
    localStorage.setItem("nexsight-theme", theme);
  }, [theme]);
  useEffect(() => { localStorage.setItem("nexsight-days", String(days)); }, [days]);
  return (
    <Ctx.Provider value={{ days, setDays, theme, toggleTheme: () => setTheme(theme === "dark" ? "light" : "dark"),
      assistantOpen, setAssistantOpen, assistantSeed,
      askAssistant: (q) => { setSeed(q + "\u200b" + Date.now()); setAssistantOpen(true); },
      drill, setDrill }}>
      {children}
    </Ctx.Provider>
  );
}

export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: async () => { const me = await api.get<Me>("/api/me"); setCsrf(me.csrf_token); return me; },
    retry: false, staleTime: 60_000 });
}

export function useApi<T>(key: unknown[], path: string | null, opts: Partial<UseQueryOptions<T>> = {}) {
  return useQuery<T>({ queryKey: key, queryFn: () => api.get<T>(path!), enabled: !!path, ...opts });
}

export const can = (me: Me | undefined, cap: string) => !!me?.scope.capabilities.includes(cap);
