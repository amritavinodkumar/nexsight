# NexSight — institutional intelligence for Microsoft Teams

NexSight turns the conversations an institution already has in Microsoft Teams into structured, evidence-backed
intelligence. It shows recurring concerns, student questions that may still need a reply, unresolved issues and
potential safety risks. **What each person sees is shaped by who they are**: their Microsoft Entra identity, their
verified role, their department and teaching responsibilities, and institutional policy.

It is not a chatbot or a college-management system. It is an *authorization-aware lens* over Teams activity, with
humans in the loop for every judgement.

| Who signs in | What NexSight becomes |
|---|---|
| Principal / Director | Institution-wide briefing, cross-department concern matrix, escalations, restricted security queue |
| Dean | The same lens limited to the divisions they are assigned |
| Head of Department | Department desk: concerns, pending student queries, faculty response *patterns* (descriptive, never performance), issues |
| Faculty | A personal workspace with *their* student queries, daily summary sentence, repeated questions, signals from their classes |
| Coordinator | The departments they coordinate, focused on timetable and academic logistics |
| Welfare officer | Wellbeing signals and conduct flags for human review, with content blurred by default |
| Administrative officer | The operational issue queue (infrastructure and administration) |
| IT administrator | Identity mapping, data sources and sync, scam/phishing flags, audit, retention |
| Signed in, no role yet | Their **own** connected Teams chats, analysed against the role they described; nothing institutional until an administrator maps a role |

---

## Quick start (Docker)

```bash
cp .env.example .env
```

```bash
docker compose up --build
```

Open <http://localhost:8080>. By default NexSight runs in **live mode** with no sample data. People choose
**Get started**, describe their role and responsibilities, then **sign in with Microsoft**. NexSight then reads
their own Teams chats and analyses them. Sign-in needs a Microsoft Entra app registration: follow the 10-minute
[quick setup](docs/MICROSOFT_INTEGRATION.md#quick-setup-sign-in-and-connect-my-teams-about-10-minutes) and put the
tenant ID, client ID and secret in `.env`.

**Demonstration mode (optional).** To explore without Microsoft, set `NEXSIGHT_DEMO_MODE=true`. NexSight then seeds
a synthetic institution with demo identities, and everything it shows is labelled *Demonstration data*. When you
switch back to `false`, the next start removes all demonstration data (`python -m app.cli purge-demo`).

Services: `db` (PostgreSQL 16 + pgvector), `redis`, `api` (FastAPI), `worker` and `beat` (Celery), and `web`
(nginx serving the SPA and proxying `/api`).

## Local development

Requirements: Python 3.12+, Node 20+, PostgreSQL 16 with the `vector` extension, and Redis (optional in
development).

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
```

```bash
cd backend && NEXSIGHT_DEMO_MODE=true .venv/bin/python -m app.cli seed-demo && NEXSIGHT_DEMO_MODE=true .venv/bin/uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to port 8000. With the default `NEXSIGHT_TASK_BACKEND=inline`,
background jobs run in-process, so neither Redis nor Celery is needed for development.

Management commands: `python -m app.cli init | seed-demo [--if-empty] | purge-demo [--force] | process [--full] | escalate | purge`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q
```

51 tests run against a real PostgreSQL database (`NEXSIGHT_TEST_DATABASE_URL`, default `nexsight_test`). They cover:

- **Permissions:** per-persona experience and navigation; HOD and teacher conversation boundaries; division
  scope; restricted security domains; view-versus-review separation; evidence redaction from insights-only
  sources; scoped drill-downs and assistant answers.
- **API:** session cookie flags, CSRF, the issue lifecycle (resolution requires notes), query ownership, report
  JSON/CSV/PDF with formula-injection escaping, role-scoped reports, preferences, admin validation and IT-admin
  lock-out protection.
- **AI:** categories, question detection, answer states (answered, partial, needs clarification), contextual
  conduct analysis (banter vs targeted vs reporting), look-alike domains and phishing, prompt-injection
  detection, and paraphrase similarity.
- **Microsoft Graph sync** against a mocked Graph: time-bounded initial sync, nextLink paging, deltaLink
  incremental rounds, edits applied without duplicates, system events skipped, replies attached, 429
  `Retry-After` honoured, retry exhaustion, and 403 recorded as a partial run. Also webhook validation-token
  echo, forged `clientState` ignored, and VTT parsing.
- **Security:** unknown LLM citations stripped; record wrapper break-out neutralised; the LLM receives only
  in-scope records; sensitive views audited; assistant audit entries carry no answer text.

Frontend: `npm run typecheck` and `npm run build`.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data model, the access model, AI pipeline, sync
- [docs/MICROSOFT_INTEGRATION.md](docs/MICROSOFT_INTEGRATION.md): app registration, app roles, permissions,
  admin consent, protected APIs, change notifications. Read this before connecting a real tenant.
- [docs/SECURITY.md](docs/SECURITY.md): threat model, authorization guarantees, privacy and ethics rules
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): production configuration, Azure and generic cloud deployment,
  operations
- [docs/DESIGN.md](docs/DESIGN.md): the design system (top pill navigation, frosted cards, dark and light artwork)

## Honest boundaries

- **Live Microsoft data requires your tenant.** Sign-in, sync, change notifications and transcripts are
  implemented against the documented Graph v1.0 endpoints and tested against a mocked Graph. They have not
  been exercised against a production tenant from this repository. Application-permission access to Teams
  messages is a Microsoft *protected API* and may need Microsoft's approval and licensing; see the integration
  guide.
- **Built-in intelligence is deterministic.** The default "local" engine uses weighted contextual rules,
  thread analysis, a feature-hashing embedder and greedy clustering. It is transparent and repeatable, and every
  output carries its rationale and a confidence. It is not a large language model. Configuring an LLM
  (Anthropic, OpenAI or Azure OpenAI) only changes how the assistant *phrases* answers: retrieval and permission
  filtering stay identical, and unknown citations are stripped.
- **Patterns are not findings.** Silent Signals are *detected patterns* until a person verifies them. Conduct
  and scam flags are for human review only. Nothing in NexSight disciplines anyone, messages on anyone's behalf,
  or treats a slow reply as negligence.
