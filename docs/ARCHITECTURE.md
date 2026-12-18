# Architecture

```
            Microsoft Entra ID (OIDC, app roles, groups)        Microsoft Graph v1.0
                         │  auth-code + PKCE (MSAL)                 │ delta / paging / webhooks
                         ▼                                          ▼
 Browser ──► nginx (SPA + /api proxy, CSP) ──► FastAPI  ◄──► PostgreSQL 16 + pgvector
   React + TS + Tailwind + Recharts              │  ▲              (records, embeddings, audit)
                                                  │  │
                                     dispatch()   ▼  │ results
                                               Redis ◄──► Celery worker + beat
                                                         (sync, AI pipeline, escalations,
                                                          subscription renewal, retention)
```

| Layer | Technology | Notes |
|---|---|---|
| UI | React 18, TypeScript, Vite, Tailwind (CSS-variable tokens), TanStack Query, Recharts, Lucide | Role-adaptive navigation and dashboards; light and dark themes; keyboard palette (⌘K) and assistant (⌘J) |
| API | FastAPI, Pydantic v2, SQLAlchemy 2 | Server-side sessions, CSRF, capability dependencies, scope-filtered queries |
| Data | PostgreSQL 16 + pgvector | `vector(384)` embeddings with cosine search (`<=>`); falls back to JSON outside PostgreSQL |
| Jobs | Celery + Redis (`NEXSIGHT_TASK_BACKEND=celery`), or in-process threads (`inline`) | Same `dispatch()` call either way |
| Identity | MSAL Python | Token cache encrypted at rest (Fernet), stored per user |
| AI | Built-in local engine; optional LLM (Anthropic, OpenAI, Azure OpenAI) for answer phrasing | Retrieval and authorization never depend on the LLM |

## Backend layout (`backend/app`)

```
core/      config, db (+ EmbeddingVector), models, capabilities & default roles, access (AccessScope),
           security (sessions, CSRF, require()), crypto, audit
services/  identity (role resolution), intel (all scoped queries + serializers), narrative, reports
           (JSON/CSV/PDF), notify (dedupe, escalations), tokens (MSAL), retention
ai/        text, embeddings, classifier, safety, pipeline, assistant, llm
graph/     client (paging, delta, throttling), sync (TeamsSync), subscriptions
api/       auth, me, dashboard, workflows, insights, admin, graph_webhook
seed/      demo (deterministic synthetic institution)
tasks.py   Celery app, beat schedule, dispatch()
cli.py     management commands
```

## Identity resolution

On every Microsoft sign-in, `services.identity.resolve_identity` rebuilds the user's Entra-derived grants:

1. **App roles** in the ID token (`roles` claim, e.g. `NexSight.HOD`) map to NexSight roles through `Role.entra_app_role`.
2. **Security groups** (`groups` claim, or a `transitiveMemberOf` lookup when the token signals group overage)
   map through `GroupRoleMapping` to a role plus an optional department/division scope and relation
   (head, member, coordinator, welfare).
3. **Administrator assignments** (`source="admin"`) are kept across logins and audited.

Roles removed in Entra disappear at the next sign-in. A user with no resolvable role is **unverified** and sees
only Notifications and Settings. Demonstration sign-in runs exactly the same resolver over simulated claims.
Users cannot pick a role.

## The access model (`core/access.py`)

`AccessScope` is computed once per request from the user's roles and assignments:

| Field | Meaning |
|---|---|
| `capabilities` | Union of role capabilities (editable by administrators) |
| `insight_scope` | `institution`, `division`, `department`, `self`, `operations` or `none`: the breadth of *aggregated* insight |
| `department_ids` | `None` (all), or the departments covered by head/coordinator/division assignments |
| `member_conversation_ids` | Conversations where Microsoft says the user is a member (synced membership) |
| `raw_conversation_ids` | Conversations whose **message text** the user may read (below) |
| `teaching_conversation_ids` | Class conversations linked to the user's teaching assignments |

Raw-text access is the intersection of:

- Microsoft membership, **or** a leadership scope that covers the department **and** the conversation's policy
  is `members_and_scope` **and** it is a standard channel synced with application access; and
- the conversation's policy is not `insights_only` (for example, student group chats).

**Aggregated insight** (counts, categories, signals) is broader than raw access: an HOD learns that "9 people
across 4 conversations report broken oscilloscopes" without reading a private group chat. Evidence lists show
unreadable items as *"text hidden: insights-only source"*.

Every list, detail, chart, drill-down, report, notification and assistant answer is computed by
`services/intel.py` through the per-entity SQL clauses on `AccessScope` (`message_clause`, `signal_clause`,
`issue_clause`, `query_clause`, `incident_clause`). Frontend hiding is cosmetic only.

## Data model (main tables)

`divisions`, `departments`, `roles`, `users`, `user_roles(source)`, `user_department_scopes(relation, source)`,
`user_division_scopes`, `teaching_assignments`, `group_role_mappings`.
`data_sources(kind, mode, is_demo)`, `teams`, `conversations(kind, policy, audience, delta_link)`,
`conversation_members(source)`, `messages(graph_id UNIQUE, embedding, redacted, is_demo)`, `message_insights`.
`student_queries`, `signals`, `signal_evidence`, `issues`, `issue_evidence`, `issue_events`,
`security_incidents(domain conduct|scam)`, `notifications`.
`sync_runs(log)`, `graph_subscriptions`, `audit_logs`, `auth_sessions`, `token_caches(encrypted)`, `app_settings`.

The schema is created with `create_all` (`python -m app.cli init`). Adopt Alembic before the first production
schema change; see DEPLOYMENT.md.

## AI pipeline (`ai/pipeline.py`, run after each sync and on demand)

1. **Classify** each new message into one of 15 categories, using weighted contextual patterns that consider the
   sender type, audience and reply context. The output includes question detection, urgency, a suggested
   handler and the rationale. Prompt-injection attempts are flagged.
2. **Answer state** of each student question, judged from its thread:
   - *unanswered*;
   - *answered* (staff answer, or peer answer plus acknowledgement);
   - *partially answered* (deferral such as "I'll check");
   - *needs clarification* (staff asked back);
   - *conversational*.

   The resulting `student_queries` rows are routed to the teacher responsible for the class. Teachers set
   pending, follow-up, answered or resolved; NexSight never replies for them.
3. **FAQ grouping** finds questions asked repeatedly, for a single clarification post.
4. **Silent Signals:** greedy centroid clustering of concern messages over a feature-hashing embedding
   (unigrams, bigrams, char-trigrams and a concept layer; threshold 0.34, compatible category pairs). It
   includes a problem-language filter, so announcements are not concerns, and excludes answered questions and
   staff messages in student spaces. Each signal stores:
   - occurrences, distinct people and conversations, and first and latest seen;
   - weekly counts, trend, confidence, impact and a suggested action;
   - evidence links.

   Signals are **detected** until a person verifies or dismisses them.
5. **Security analysis:**
   - *Conduct* is contextual: targeting, repetition toward the same person within 14 days, reporting context
     ("someone called me…") and banter markers mitigate.
   - *Scam* analysis checks look-alike and abuse-prone domains, shorteners, and credential or payment requests,
     plus authority claims that don't match the sender's verified role.

   Both create `security_incidents` for restricted human review.
6. **Proposed issues:** high-impact signals with confidence ≥ 0.7 become issues in *awaiting verification*.
   Nothing auto-assigns to a person.

Notifications are deduplicated. Escalation reminders use priority windows: critical 24h, high 48h, medium 5d
and low 10d.

## Assistant (`ai/assistant.py`)

1. Parse the intent and entities (department, category, time window, "mine").
2. Retrieve **only through the scoped `intel` queries**, plus pgvector semantic search restricted to
   `raw_conversation_ids`.
3. Compose a deterministic grounded answer where every statement cites `[S#]` signal, `[I#]` issue, `[Q#]` query,
   `[M#]` message or `[D#]` department.
4. Optionally, an LLM rewrites the answer from the same records, wrapped as untrusted `<record>` data. Citations
   it invents are stripped.

## Synchronisation (`graph/sync.py`)

| Source | Endpoint | Incremental strategy |
|---|---|---|
| Channel messages | `/teams/{id}/channels/{id}/messages/delta` | First run filtered to `lastModifiedDateTime gt now-60d` (never full history); later runs follow the stored `@odata.deltaLink`. Replies are refreshed for changed roots and threads active in the last 14 days. |
| Chats (delegated only) | `/me/chats`, `/chats/{id}/messages` | Watermark on `lastModifiedDateTime` with `$orderby desc`. 1:1 chats are opt-in per source. |
| Meeting transcripts | `/users/{organizer}/onlineMeetings/getAllTranscripts(...)` + `/content?$format=text/vtt` | Window from `startDateTime`; VTT parsed per speaker turn |
| Membership | `/teams/{id}/members`, private/shared channel `/members` | Replaced each run; removal in Teams removes access in NexSight |

Messages are keyed by `"<conversation graph id>|<message id>"` (unique), so re-delivery updates rows instead of
duplicating them. Edits and deletions are applied. `GraphClient` follows `@odata.nextLink`, honours `Retry-After`
on 429/503/504 and backs off on transport errors. Every run writes a `sync_runs` row with counts and a log that
is visible under Administration → Data sources. Triggers: manual, scheduled (beat, every
`NEXSIGHT_SYNC_INTERVAL_MINUTES`) and webhook (change notifications enqueue a delta sync for that source).

Demonstration sources never call Microsoft; "Re-run analysis" re-runs the pipeline over the synthetic records.
