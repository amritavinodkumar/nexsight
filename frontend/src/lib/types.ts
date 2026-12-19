export type Experience = "institution" | "division" | "department" | "teacher" | "welfare" | "operations" | "it" | "personal" | "unverified";

export interface Me {
  user: { id: number; name: string; email: string; title: string | null; is_demo: boolean; mapping_verified: boolean };
  auth_method: "entra" | "demo";
  csrf_token: string;
  roles: { key: string; name: string; source: string; scope_level: string }[];
  primary_role: string | null;
  departments: { id: number; code: string; name: string; relation: string; source: string }[];
  divisions: { id: number; name: string }[];
  teaching: { subject: string; class: string; conversation_id: number | null }[];
  experience: Experience;
  profile: Profile | null;
  onboarding: { profile_complete: boolean; teams_connected: boolean; channels_enabled: boolean;
                microsoft_configured: boolean; needs_onboarding: boolean };
  scope: { insight_scope: string; department_ids: number[] | null; conversations_readable: number;
           conversations_member: number; capabilities: string[]; teaching_conversations: number[] };
  nav: { key: string; label: string; path: string }[];
  demo_mode: boolean;
  preferences: Record<string, unknown>;
  notification_prefs: Record<string, boolean>;
}

export interface Signal {
  id: number; title: string; description: string; category: string; category_label: string;
  department: string | null; departments: string[]; occurrences: number; distinct_conversations: number;
  distinct_senders: number; first_seen: string; last_seen: string; confidence: number;
  impact: "low" | "medium" | "high"; trend: "rising" | "steady" | "falling" | "new"; weekly_counts: number[];
  state: "detected" | "under_review" | "verified" | "dismissed" | "promoted"; suggested_action: string;
  keywords: string[]; issue_id: number | null; review_note: string | null;
}

export interface Issue {
  id: number; ref: string; title: string; description: string; category: string; category_label: string;
  department: string | null; department_id: number | null; priority: "low" | "medium" | "high" | "critical";
  status: string; assignee: string | null; assignee_id: number | null; source: string; created_at: string;
  updated_at: string; due_at: string | null; escalation_level: number; resolution_notes: string | null;
  is_demo: boolean; overdue: boolean;
}

export interface QueryRow {
  id: number; message_id: number; conversation_id: number; status: "pending" | "answered" | "follow_up" | "resolved"; ai_state: string;
  subject: string | null; category: string; category_label: string; department: string | null; asked_at: string;
  age_hours: number; first_response_at: string | null; assignee: string | null; assignee_id: number | null;
  faq_key: string | null; conversation: string; conversation_kind: string; class_label: string | null;
  text: string | null; visible: boolean; student: string | null; web_url: string | null;
  status_set_by_human: boolean; is_demo: boolean;
}

export interface MessageRef {
  id: number; created_at: string; conversation_id: number; conversation_kind: string; department?: string | null;
  visible: boolean; conversation: string; sender?: string; sender_type?: string; text?: string;
  web_url?: string | null; reason?: string; category?: string; category_label?: string; injection_flag?: boolean;
  similarity?: number; is_demo?: boolean;
}

export interface QuerySummary {
  total: number; pending: number; follow_up: number; answered: number; resolved: number;
  by_subject: { name: string; value: number }[]; by_category: { name: string; value: number }[];
  age_buckets: { name: string; value: number }[]; median_response_h: number | null;
  weekly: { week: string; asked: number; responded: number; median_response_h: number | null }[];
  faqs: { key: string; count: number; subject: string | null; example: string | null; open: number }[];
  oldest_pending_h: number;
}

export interface DeptOverview {
  id: number; code: string; name: string; division: string | null; messages: number; concerns: number;
  concerns_prev: number; concern_change: number | null; pending_queries: number; stale_queries: number;
  open_issues: number; signals: number; high_signals: number;
}

export interface Profile {
  preferred_name: string | null; institution_name: string | null; institution_type: string | null;
  position: string | null; department: string | null; responsibilities: string[]; audiences: string[];
  subjects: { subject: string; class: string | null }[]; notes: string | null; completed?: boolean; updated_at?: string | null;
}

export interface TeamsStatus {
  microsoft_configured: boolean; connected: boolean; granted_scopes: string[]; chats_enabled: boolean;
  channels_enabled: boolean; signed_in_with_microsoft: boolean;
  source: { id: number; status: string; status_detail: string | null; enabled: boolean; chat_types: string[];
            include_channels: boolean; last_synced_at: string | null } | null;
  counts: { chats: number; channels: number; messages: number };
  runs: { id: number; status: string; trigger: string; started_at: string; finished_at: string | null; messages_new: number;
          conversations: number; error: string | null; log: { at: string; level: string; msg: string }[] }[];
}

export interface WaitingItem {
  message_id: number; conversation_id: number; conversation: string; conversation_kind: string; sender: string | null;
  text: string; asked_at: string; category: string; subject: string | null; matches_profile: boolean; urgency: number;
  web_url: string | null; mentioned: boolean;
}
