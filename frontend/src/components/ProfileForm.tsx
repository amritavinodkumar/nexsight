import { useState } from "react";
import clsx from "clsx";
import { Check, Plus, X } from "lucide-react";
import type { Profile } from "../lib/types";
import { AUDIENCES, INSTITUTION_TYPES, RESPONSIBILITIES } from "../lib/profile";

type Section = "about" | "work";

/** Self-described profile. It shapes how NexSight reads *your own* Teams; it never grants institutional access. */
export function ProfileForm({ value, onChange, sections = ["about", "work"] }: {
  value: Profile; onChange: (p: Profile) => void; sections?: Section[];
}) {
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => onChange({ ...value, [k]: v });
  const toggle = (k: "responsibilities" | "audiences", key: string) =>
    set(k, value[k].includes(key) ? value[k].filter((x) => x !== key) : [...value[k], key]);
  return (
    <div className="space-y-6">
      {sections.includes("about") && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="What should we call you?" value={value.preferred_name} onChange={(v) => set("preferred_name", v)} placeholder="e.g. Dr. Meera" max={80} />
          <Text label="Your position" required value={value.position} onChange={(v) => set("position", v)} placeholder="e.g. Assistant Professor, HOD, Principal" max={120} />
          <Text label="Institution name" required value={value.institution_name} onChange={(v) => set("institution_name", v)} placeholder="e.g. St. Mary's College" max={160} />
          <label className="block">
            <span className="text-xs font-semibold text-muted">Type of institution</span>
            <select className="input mt-1.5" value={value.institution_type ?? ""} onChange={(e) => set("institution_type", e.target.value || null)}>
              <option value="">Choose…</option>
              {Object.entries(INSTITUTION_TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          <div className="sm:col-span-2">
            <Text label="Department or section" value={value.department} onChange={(v) => set("department", v)} placeholder="e.g. Computer Science, Examinations cell, Administration" max={120} />
          </div>
        </div>)}

      {sections.includes("work") && (<>
        <div>
          <div className="text-xs font-semibold text-muted">What do you handle? <span className="font-normal text-faint">Pick everything that applies.</span></div>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.entries(RESPONSIBILITIES).map(([k, l]) => <Chip key={k} on={value.responsibilities.includes(k)} onClick={() => toggle("responsibilities", k)}>{l}</Chip>)}
          </div>
        </div>
        <div>
          <div className="text-xs font-semibold text-muted">Who messages you most on Teams?</div>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.entries(AUDIENCES).map(([k, l]) => <Chip key={k} on={value.audiences.includes(k)} onClick={() => toggle("audiences", k)}>{l}</Chip>)}
          </div>
        </div>
        <Subjects value={value.subjects} onChange={(v) => set("subjects", v)} />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Anything else NexSight should know about your work? <span className="font-normal text-faint">Optional</span></span>
          <textarea className="input mt-1.5 min-h-[84px]" maxLength={1500} value={value.notes ?? ""} onChange={(e) => set("notes", e.target.value)}
            placeholder="e.g. I coordinate the final-year projects and handle lab scheduling for the second years." />
        </label>
      </>)}
    </div>
  );
}

function Text({ label, value, onChange, placeholder, required, max }: {
  label: string; value: string | null; onChange: (v: string) => void; placeholder?: string; required?: boolean; max: number;
}) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-muted">{label}{required && <span className="text-rose"> *</span>}</span>
      <input className="input mt-1.5" value={value ?? ""} maxLength={max} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
      className={clsx("inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition",
        on ? "border-transparent bg-ink text-canvas" : "border-line-strong/60 text-muted hover:text-ink hover:bg-raised")}>
      {on && <Check size={13} />}{children}
    </button>
  );
}

function Subjects({ value, onChange }: { value: Profile["subjects"]; onChange: (v: Profile["subjects"]) => void }) {
  const [subject, setSubject] = useState("");
  const [cls, setCls] = useState("");
  const add = () => {
    if (!subject.trim() || value.length >= 20) return;
    onChange([...value, { subject: subject.trim().slice(0, 80), class: cls.trim().slice(0, 60) || null }]);
    setSubject(""); setCls("");
  };
  return (
    <div>
      <div className="text-xs font-semibold text-muted">Subjects or classes you teach <span className="font-normal text-faint">Optional — helps spot questions about them</span></div>
      <div className="mt-2 flex flex-wrap gap-2">
        {value.map((s, i) => (
          <span key={i} className="inline-flex items-center gap-1.5 rounded-full bg-raised px-3 py-1.5 text-sm">
            <b className="font-semibold">{s.subject}</b>{s.class && <span className="text-faint">{s.class}</span>}
            <button type="button" aria-label={`Remove ${s.subject}`} onClick={() => onChange(value.filter((_, j) => j !== i))} className="text-faint hover:text-ink"><X size={13} /></button>
          </span>))}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <input className="input !w-auto flex-1 min-w-[160px]" placeholder="Subject, e.g. DBMS" value={subject} maxLength={80}
          onChange={(e) => setSubject(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())} />
        <input className="input !w-auto flex-1 min-w-[120px]" placeholder="Class, e.g. CSE 3A" value={cls} maxLength={60}
          onChange={(e) => setCls(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())} />
        <button type="button" className="btn-outline" onClick={add} disabled={!subject.trim()}><Plus size={14} />Add</button>
      </div>
    </div>
  );
}
