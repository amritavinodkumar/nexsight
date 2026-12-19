import type { Profile } from "./types";

/** Mirrors backend/app/services/personal.py — keys are validated server-side. */
export const RESPONSIBILITIES: Record<string, string> = {
  teaching: "Teaching classes", student_queries: "Answering student questions", exams: "Exams & assessment",
  timetable: "Timetable & scheduling", department_admin: "Department administration", faculty_coordination: "Coordinating faculty",
  student_welfare: "Student welfare & counselling", admissions: "Admissions", infrastructure: "Labs, facilities & infrastructure",
  it_systems: "IT & digital systems", leadership: "Institution leadership", research: "Research & project supervision",
  placements: "Placements & internships",
};
export const AUDIENCES: Record<string, string> = {
  students: "Students", faculty: "Faculty & staff", parents: "Parents", administration: "Administration", external: "External partners",
};
export const INSTITUTION_TYPES: Record<string, string> = {
  school: "School", college: "College", university: "University", institute: "Institute / polytechnic",
  coaching: "Coaching / training centre", other: "Other",
};

export const emptyProfile = (): Profile => ({
  preferred_name: "", institution_name: "", institution_type: null, position: "", department: "",
  responsibilities: [], audiences: [], subjects: [], notes: "",
});

const KEY = "nexsight-pending-profile";
/** The profile is kept in this browser only until Microsoft sign-in completes, then saved to the account and removed. */
export const pendingProfile = {
  get: (): Profile | null => { try { const v = localStorage.getItem(KEY); return v ? JSON.parse(v) : null; } catch { return null; } },
  set: (p: Profile) => localStorage.setItem(KEY, JSON.stringify(p)),
  clear: () => localStorage.removeItem(KEY),
};

export const profileValid = (p: Profile) => (p.institution_name ?? "").trim().length >= 2 && (p.position ?? "").trim().length >= 2;
