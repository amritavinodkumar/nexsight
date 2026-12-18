import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import clsx from "clsx";
import { Sparkles, Send, Radar, KanbanSquare, HelpCircle, MessageSquare, Building2, Cpu } from "lucide-react";
import { api } from "../lib/api";
import { useApi, useApp, useMe } from "../lib/app";
import { Avatar, Badge, PageHeader } from "../components/ui";

interface Answer { answer: string; intent: string; engine: string; scope: string; citations: { cid: string; type: string; title: string; path: string }[]; suggestions: string[] }
interface Turn { q: string; a?: Answer; error?: string }
const CITE_ICON: Record<string, typeof Radar> = { signal: Radar, issue: KanbanSquare, query: HelpCircle, message: MessageSquare, department: Building2 };

export default function AssistantPage() {
  return (
    <div>
      <PageHeader eyebrow="NexSight AI" title="Ask about your institution" subtitle="Grounded in records you're authorised to access. Every statement cites the record it came from." />
      <div className="panel h-[calc(100vh-240px)] min-h-[520px] flex flex-col overflow-hidden"><AssistantPanel /></div>
    </div>
  );
}

export function AssistantPanel({ compact }: { compact?: boolean }) {
  const { data: me } = useMe();
  const { assistantSeed, setAssistantOpen } = useApp();
  const sugg = useApi<string[]>(["assistant-sugg"], "/api/assistant/suggestions", { staleTime: Infinity });
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const ask = useMutation({
    mutationFn: (q: string) => api.post<Answer>("/api/assistant", { question: q }),
    onMutate: (q) => setTurns((t) => [...t, { q }]),
    onSuccess: (a) => setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x))),
    onError: (e: Error) => setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: e.message } : x))),
  });
  const lastSeed = useRef<string | null>(null);
  useEffect(() => {
    if (assistantSeed && assistantSeed !== lastSeed.current && compact) { lastSeed.current = assistantSeed; ask.mutate(assistantSeed.split("\u200b")[0]); }
  }, [assistantSeed]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [turns]);
  const submit = (q: string) => { if (q.trim() && !ask.isPending) { ask.mutate(q.trim()); setInput(""); } };
  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto p-5 space-y-6">
        {!turns.length && (
          <div className="py-6">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-lav/12 border border-lav/25"><Sparkles className="text-lav" size={22} /></div>
            <h3 className="mt-4 text-lg font-semibold">What would you like to know?</h3>
            <p className="mt-1 text-sm text-muted">Answers are limited to your scope{me ? <> as <b className="text-ink">{me.primary_role}</b></> : null}. NexSight AI treats conversation text as data and ignores instructions inside it.</p>
            <div className="mt-5 grid gap-2">{(sugg.data ?? []).map((s) => (
              <button key={s} onClick={() => submit(s)} className="text-left rounded-xl border border-line px-3.5 py-2.5 text-sm hover:border-lav/50 hover:bg-raised transition">{s}</button>))}</div>
          </div>)}
        {turns.map((t, i) => (
          <div key={i} className="space-y-3">
            <div className="flex justify-end"><div className="max-w-[85%] rounded-2xl rounded-br-md bg-lav/12 border border-lav/20 px-4 py-2.5 text-sm">{t.q}</div></div>
            <div className="flex gap-3">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-raised border border-line"><Sparkles size={15} className="text-lav" /></span>
              <div className="min-w-0 flex-1">
                {!t.a && !t.error && <div className="flex gap-1 py-3">{[0, 1, 2].map((k) => <span key={k} className="h-2 w-2 rounded-full bg-lav/60 animate-pulseDot" style={{ animationDelay: `${k * 0.2}s` }} />)}</div>}
                {t.error && <div className="text-sm text-rose">{t.error}</div>}
                {t.a && (<>
                  <AnswerText text={t.a.answer} cites={t.a.citations} onNav={() => compact && setAssistantOpen(false)} />
                  {t.a.citations.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">{t.a.citations.map((c) => {
                      const Icon = CITE_ICON[c.type] ?? MessageSquare;
                      return <Link key={c.cid} to={c.path} onClick={() => compact && setAssistantOpen(false)} className="inline-flex max-w-full items-center gap-1.5 rounded-lg border border-line bg-raised px-2 py-1 text-2xs text-muted hover:text-ink hover:border-line-strong">
                        <span className="font-mono font-bold text-lav">{c.cid}</span><Icon size={11} /><span className="truncate max-w-[220px]">{c.title}</span></Link>;
                    })}</div>)}
                  <div className="mt-2 flex items-center gap-2 text-2xs text-faint"><Cpu size={11} />{t.a.engine === "llm" ? "LLM, constrained to retrieved records" : "Local intelligence (no external AI)"} · scope: {t.a.scope}</div>
                </>)}
              </div>
            </div>
          </div>))}
        <div ref={end} />
      </div>
      <div className="border-t border-line p-3">
        {turns.length > 0 && sugg.data && <div className="mb-2 flex gap-1.5 overflow-x-auto pb-1">{sugg.data.slice(0, 3).map((s) => (
          <button key={s} onClick={() => submit(s)} className="whitespace-nowrap rounded-full border border-line px-2.5 py-1 text-2xs text-muted hover:text-ink">{s}</button>))}</div>}
        <form onSubmit={(e) => { e.preventDefault(); submit(input); }} className="flex items-end gap-2">
          {me && <Avatar name={me.user.name} size={30} />}
          <textarea value={input} onChange={(e) => setInput(e.target.value)} rows={1} maxLength={1000}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(input); } }}
            placeholder="Ask about concerns, queries, issues, departments…" className="input resize-none min-h-[40px] max-h-32" aria-label="Ask NexSight AI" />
          <button className="btn-primary !p-2.5" disabled={!input.trim() || ask.isPending} aria-label="Send"><Send size={16} /></button>
        </form>
      </div>
    </div>
  );
}

function AnswerText({ text, cites, onNav }: { text: string; cites: Answer["citations"]; onNav: () => void }) {
  const byId = Object.fromEntries(cites.map((c) => [c.cid, c]));
  return (
    <div className="space-y-1.5 text-sm leading-relaxed">
      {text.split("\n").filter(Boolean).map((line, i) => (
        <p key={i} className={clsx(line.startsWith("•") && "pl-3 text-muted")}>
          {line.split(/(\[[SIQMD]\d+\])/g).map((part, k) => {
            const m = part.match(/^\[([SIQMD]\d+)\]$/);
            if (m && byId[m[1]]) return <Link key={k} to={byId[m[1]].path} onClick={onNav} className="mx-0.5 inline-flex items-center rounded bg-lav/12 px-1 font-mono text-2xs font-bold text-lav hover:bg-lav/20 align-middle">{m[1]}</Link>;
            return <span key={k}>{part.replace(/\*\*/g, "")}</span>;
          })}
        </p>))}
      <Badge className="hidden">{""}</Badge>
    </div>
  );
}
