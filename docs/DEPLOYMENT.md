# Deployment

## Production configuration

Copy `.env.example` and set at least the following. Production start-up **refuses to run** if any guarded value
is unsafe.

| Variable | Production value |
|---|---|
| `NEXSIGHT_ENV` | `production` |
| `NEXSIGHT_DEMO_MODE` | `false` (guarded) |
| `NEXSIGHT_SECRET_KEY` | 48+ random bytes (guarded) |
| `NEXSIGHT_TOKEN_ENCRYPTION_KEY` | Fernet key (guarded) |
| `NEXSIGHT_COOKIE_SECURE` | `true` (guarded) |
| `NEXSIGHT_PUBLIC_API_URL` / `NEXSIGHT_FRONTEND_URL` | Your public HTTPS origin, e.g. `https://nexsight.example.edu` |
| `NEXSIGHT_MS_TENANT_ID`, `NEXSIGHT_MS_CLIENT_ID`, `NEXSIGHT_MS_CLIENT_SECRET` | From the app registration (see MICROSOFT_INTEGRATION.md) |
| `NEXSIGHT_GRAPH_WEBHOOK_CLIENT_STATE` | Random string (guarded when Microsoft is configured) |
| `NEXSIGHT_DATABASE_URL` | Managed PostgreSQL 16 with the `vector` extension available |
| `NEXSIGHT_REDIS_URL` | Managed Redis |
| `NEXSIGHT_TASK_BACKEND` | `celery` |
| `NEXSIGHT_INSTITUTION_EMAIL_DOMAINS`, `NEXSIGHT_STUDENT_UPN_REGEX` | Your domains and student account pattern (used to tell students from staff) |

Keep secrets in a secret manager (Azure Key Vault, AWS Secrets Manager, GCP Secret Manager) injected as
environment variables. Never bake them into images.

## Topology

```
Internet ─► TLS (load balancer / ingress / Front Door) ─► web (nginx, :80) ─► api (:8000)
                                                                              │
                                     worker, beat (same api image) ◄─ Redis ─┤
                                                                              └─► PostgreSQL + pgvector
```

- Serve the SPA and API from **one origin** (nginx proxies `/api`), so cookies, CSRF and CSP need no CORS.
- Run **exactly one `beat`** replica. `api` and `worker` scale horizontally.
- `api` exposes `/api/health` for liveness and readiness probes (the image has a `HEALTHCHECK`).
- Graph change notifications need the public HTTPS origin to reach `/api/graph/notifications`. Allow Microsoft
  Graph's inbound traffic through any WAF.

## Docker Compose (single VM)

```bash
docker compose up -d --build
```

Put a TLS-terminating reverse proxy (Caddy, Traefik, or an nginx with certbot) in front of port 8080, or change
the `web` port mapping. Remove the `seed-demo --if-empty` step from the `api` command once demo mode is off. It
is already a no-op when `NEXSIGHT_DEMO_MODE=false`.

## Azure (natural fit for a Teams-centric deployment)

| Component | Azure service |
|---|---|
| web, api, worker, beat | **Azure Container Apps**: four apps from two images. `beat` has min = max = 1 replica. `api` has HTTP ingress; `web` has external ingress with a custom domain and a managed certificate. |
| Database | **Azure Database for PostgreSQL – Flexible Server** (v16). Allow-list the `VECTOR` extension under *Server parameters → azure.extensions*. |
| Redis | **Azure Cache for Redis** (TLS: use a `rediss://` URL) |
| Secrets | **Key Vault** references in Container Apps secrets; a managed identity for Key Vault access |
| Images | **Azure Container Registry** |
| Logs | Container Apps → Log Analytics |

The nginx config resolves the `api` service by name. On Container Apps, set the `web` app's upstream to the
`api` app's internal FQDN, or let Container Apps' ingress route `/api` directly to the `api` app and serve the
SPA from `web`.

## AWS / GCP

- **AWS:** ECS on Fargate (services for api, worker, web; a single-task service for beat), RDS PostgreSQL 16
  with `pgvector`, ElastiCache Redis, an ALB with ACM certificates, and Secrets Manager.
- **GCP:** Cloud Run for api and web (min instances 1 for api, so webhooks answer quickly); worker and beat on
  Cloud Run with always-allocated CPU, or GKE Autopilot; Cloud SQL for PostgreSQL 16 with `pgvector`;
  Memorystore Redis; Secret Manager.

## Kubernetes

Use one Deployment each for `api` (with an HPA), `worker` (with an HPA) and `web`, plus a Deployment for `beat`
with `replicas: 1` and `strategy: Recreate`. Add an Ingress with TLS routing `/` to `web`. In nginx, replace the
Docker DNS resolver line with your cluster DNS service IP (for example `kube-dns.kube-system.svc.cluster.local`),
or point `proxy_pass` at the `api` Service. Use readiness and liveness probes on `/api/health`.

## Database

- Initialise with `python -m app.cli init`. It is idempotent: it creates the `vector` extension and the tables.
- **Before the first schema change in production, adopt Alembic.** Generate a baseline migration from the
  current models and use migrations from then on. The repository ships `create_all` for initial set-up only.
- Back up with managed point-in-time restore. The token cache is encrypted with `NEXSIGHT_TOKEN_ENCRYPTION_KEY`;
  back up that key separately, because losing it only forces users to sign in again.
- Changing the embedding provider or dimension requires re-embedding: `python -m app.cli process --full`.

## Operations

| Task | How |
|---|---|
| Connect Teams / check sync health | Administration → Data sources (run history, per-run logs, *needs consent* status) |
| Manual sync | "Sync now" on a source; or `POST /api/admin/sources/{id}/sync` |
| Re-run analysis | `python -m app.cli process` (`--full` re-classifies everything) |
| Escalation reminders | Hourly via beat; manual: `python -m app.cli escalate` |
| Retention | Daily via beat; manual: Administration → Retention → *Apply retention now* or `python -m app.cli purge` |
| Audit review | Administration → Audit log |
| Upgrades | Build new images, run `python -m app.cli init` (and migrations once Alembic is adopted), then roll `api` and `worker`, and finally `beat` |

## Verifying a deployment

1. `curl https://<host>/api/health` returns `demo_mode: false`, `microsoft_configured: true` and
   `task_backend: celery`.
2. Response headers on `/` include `Content-Security-Policy` and `X-Frame-Options: DENY`.
3. Sign in with a test account for each role you use and compare the experience with the README's role table.
4. Connect one Team and confirm a sync run appears with message counts, and that the worker logs show
   `nexsight.sync_source … succeeded`.
5. Confirm that `docker compose logs beat` (or your platform's equivalent) shows the schedule running.

## What was verified in this repository

The compose stack (pgvector, Redis, API, Celery worker and beat, nginx) was built and run end to end:

- Health checks passed.
- A demo sign-in and a CSRF-protected manual sync were dispatched to and completed by the Celery worker.
- A PDF export was produced.
- SPA deep links resolved, and the API stayed reachable after it restarted.
- Every persona's pages rendered in Chromium with no console errors under the production CSP.

Cloud-provider deployments are documented above but were not provisioned from here.
