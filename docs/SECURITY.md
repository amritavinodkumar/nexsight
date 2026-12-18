# Security, privacy and ethics

## Principles enforced in code

| Principle | Where it is enforced |
|---|---|
| Access is the intersection of Microsoft membership, role capabilities, department/teaching assignments and conversation policy | `core/access.py` (`AccessScope`), used by every query in `services/intel.py` |
| No frontend-only security | Every endpoint depends on `require(...)`; lists, details, charts, drill-downs, reports, notifications and assistant retrieval are SQL-filtered |
| An HOD does not automatically read private conversations; a teacher does not read all departmental conversations | Raw text needs membership (or `members_and_scope` on standard channels); `insights_only` conversations are never readable. Covered by tests in `tests/test_permissions.py` |
| Patterns are not incidents | Signals start as *detected*; issues proposed by AI start in *awaiting verification*; UI labels say "detected pattern, not a verified incident" |
| No automatic accusation or discipline | Conduct and scam flags only create review items; review outcomes (*under review, confirmed, referred to policy process, false positive*) trigger nothing against a person; reports carry the same disclaimer |
| No acting on behalf of teachers | NexSight never posts to Teams; query statuses are set by the teacher; response-time figures are labelled descriptive, never performance |
| Demonstration data never masquerades as live data | `is_demo` on sources, conversations and messages; a persistent *Demonstration data* badge; report headers state *DEMONSTRATION DATA* |

## Authentication and sessions

- Microsoft Entra ID authorization-code flow with PKCE (MSAL). Tenant allow-list on `tid`. No passwords are handled.
- Opaque session id in an **HttpOnly, SameSite=Lax** cookie (`Secure` in production). Only a SHA-256 hash of the
  id is stored (`auth_sessions`). Sessions expire after `NEXSIGHT_SESSION_TTL_HOURS`. Logout destroys the session.
- **CSRF:** every non-GET request must send `x-csrf-token` matching the session's token, compared in constant
  time. Combined with SameSite cookies and a same-origin deployment (nginx proxies `/api`), CORS is unnecessary
  in production.
- Microsoft token caches are encrypted with Fernet (`NEXSIGHT_TOKEN_ENCRYPTION_KEY`) and stored per user. Access
  tokens never reach the browser.
- Production start-up refuses: demo mode on, default `SECRET_KEY`, a missing token-encryption key, insecure
  cookies, or a default webhook `clientState` when Microsoft is configured.

## Restricted security intelligence

- Conduct incidents are visible with `view_security_conduct` (default: Principal, Welfare Officer). Scam and
  phishing incidents need `view_security_scam` (default: Principal, IT Admin). Recording a review outcome needs
  `review_security` (default: Welfare Officer, IT Admin), which is separate from viewing. The Principal sees
  flags but does not record outcomes. All defaults are editable in Administration → Roles & capabilities.
- Flagged content is **blurred by default**; reviewers reveal it deliberately. Opening an incident is audited.
- Detection is contextual. Targeting, repetition toward the same person within 14 days, reporting context
  (someone describing what happened to them) and banter markers all affect the score. A single keyword does not
  create an incident.

## Prompt-injection defences (assistant)

1. Retrieval happens **after** permission filtering, so the model can never be talked into revealing records it
   was not given.
2. Message text is wrapped in `<record>` elements labelled as untrusted data, with angle brackets neutralised so
   text cannot close the wrapper. Messages matching injection patterns are flagged inside the context.
3. The system prompt forbids following instructions found in records, speculating about individuals, or
   recommending discipline.
4. Citations not present in the supplied records are stripped from the output, which is rendered as plain text.
5. With the default local engine, no external model is involved at all.

## Audit

`audit_logs` records sign-ins, tenant rejections, role, group and assignment changes, data-source changes and
syncs, conversation-policy changes, incident views and reviews, report exports, retention changes and purges,
and assistant queries. Assistant entries store the intent and citation count only, never the answer text, so
the audit log itself does not accumulate sensitive content. Audit entries are visible to `view_audit` holders.

## Data minimisation and retention

- The first sync covers 60 days by default, never the full history. 1:1 chats are not synced unless explicitly
  enabled on a delegated source owned by that user.
- Retention (`Administration → Retention`, default 180 days) **redacts message bodies** older than the window
  daily. Aggregates, issues and audit entries remain.
- Students are data subjects, not users. NexSight has no student login and stores only what Teams provides
  (display name, UPN) to attribute messages.

## Monitoring ethics

NexSight reads only conversations an administrator has explicitly connected, through permissions the tenant
administrator consented to, under policies visible in the admin console. It is not covert monitoring: institutions
should inform staff and students through their acceptable-use and privacy notices that Teams activity in connected
spaces is analysed for institutional-improvement and safety purposes, and should involve their data-protection
officer before connecting student spaces.

## Reporting a vulnerability

Report suspected vulnerabilities privately to the institution's IT security contact. Do not include real personal
data in reports.
