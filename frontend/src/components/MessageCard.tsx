import { ExternalLink, ShieldAlert, Lock } from "lucide-react";
import type { MessageRef } from "../lib/types";
import { dateTime, catColor } from "../lib/format";
import { Avatar, Badge } from "./ui";

export function MessageCard({ m, compact }: { m: MessageRef; compact?: boolean }) {
  if (!m.visible) {
    return (
      <div className="flex items-start gap-3 rounded-xl border border-dashed border-line-strong bg-sunken/40 p-3">
        <span className="grid h-7 w-7 place-items-center rounded-full bg-raised text-faint"><Lock size={13} /></span>
        <div className="min-w-0 text-xs text-muted">
          <div className="font-medium text-ink/80">Message in a {m.conversation_kind.replace("_", " ")}{m.department ? ` · ${m.department}` : ""}</div>
          <div>{dateTime(m.created_at)} · text hidden: {m.reason}</div>
        </div>
      </div>);
  }
  return (
    <div className="rounded-xl border border-line bg-surface p-3">
      <div className="flex items-center gap-2">
        <Avatar name={m.sender ?? "?"} size={24} tone={m.sender_type === "faculty" ? "cyan" : "azure"} />
        <span className="text-sm font-medium truncate">{m.sender}</span>
        <span className="text-2xs text-faint">{m.sender_type}</span>
        <span className="ml-auto text-2xs text-faint whitespace-nowrap">{dateTime(m.created_at)}</span>
      </div>
      <p className={compact ? "mt-2 text-sm line-clamp-2" : "mt-2 text-sm leading-relaxed"}>{m.text}</p>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-2xs text-faint">
        <span className="truncate">{m.conversation}</span>
        {m.category_label && <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: catColor(m.category ?? "") }} />{m.category_label}</Badge>}
        {m.similarity !== undefined && <span>similarity {Math.round(m.similarity * 100)}%</span>}
        {m.injection_flag && <Badge tone="rose" icon={<ShieldAlert size={11} />}>Instruction-like text · treated as data</Badge>}
        {m.web_url ? <a href={m.web_url} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-lav hover:underline">Open in Teams <ExternalLink size={11} /></a>
          : m.is_demo && <span className="ml-auto">Simulated record · no Teams link</span>}
      </div>
    </div>
  );
}
