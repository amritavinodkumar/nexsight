export function ago(iso: string | null | undefined): string {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function ageLabel(hours: number): string {
  if (hours < 1) return "<1h";
  if (hours < 24) return `${Math.round(hours)}h`;
  return `${Math.floor(hours / 24)}d`;
}

export const date = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—";
export const dateTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
export const pct = (v: number) => `${Math.round(v * 100)}%`;
export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
export const plural = (n: number, w: string, p?: string) => `${n} ${n === 1 ? w : p ?? w + "s"}`;
export const initials = (name: string) =>
  name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();

/** Category palette: stable hue per concern category (used across every chart). */
export const CATEGORY_COLORS: Record<string, string> = {
  academic_question: "rgb(var(--azure))", examination: "rgb(var(--lav))", assignment: "#8b7cf6",
  timetable: "rgb(var(--cyan))", faculty_concern: "#7dd3fc", student_welfare: "rgb(var(--rose))",
  infrastructure: "rgb(var(--amber))", administrative: "#c4a484", communication_gap: "rgb(var(--mint))",
  harassment: "rgb(var(--rose))", scam: "rgb(var(--rose))", general: "rgb(var(--faint))",
};
export const catColor = (c: string) => CATEGORY_COLORS[c] ?? "rgb(var(--muted))";
