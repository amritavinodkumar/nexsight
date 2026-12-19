# Microsoft Entra ID & Microsoft Graph integration

This guide covers connecting NexSight to a real Microsoft 365 tenant. Until these settings exist, the
**Sign in with Microsoft** button is disabled. No simulated data is ever presented as live Teams data, and with
`NEXSIGHT_DEMO_MODE=false` (the default) there is no simulated data at all.

## Quick setup: sign-in and "connect my Teams" (about 10 minutes)

This is all that's needed for people to sign in, describe their role and connect their **own** Teams chats.

**You need:** a Microsoft 365 work or school account that is allowed to register apps. If you don't have one, the
free [Microsoft 365 Developer Program](https://developer.microsoft.com/microsoft-365/dev-program) sandbox (when
your account qualifies) gives you a tenant where you are the administrator. A personal @outlook.com account can't
use Teams chat APIs.

1. Open <https://entra.microsoft.com> → **Identity → Applications → App registrations → New registration**.
   - Name: `NexSight`.
   - Supported account types: **Accounts in this organizational directory only**.
   - Redirect URI: platform **Web**, value `http://localhost:8080/api/auth/callback` for a local Docker run.
     In production use `https://<your-host>/api/auth/callback`. It must equal `NEXSIGHT_PUBLIC_API_URL` +
     `/api/auth/callback` exactly.
   - Click **Register**.
2. On the app's **Overview** page, copy the **Application (client) ID** and the **Directory (tenant) ID**.
3. **Certificates & secrets → Client secrets → New client secret.** Copy the secret's **Value** (not its ID). It is
   shown only once.
4. **API permissions → Add a permission → Microsoft Graph → Delegated permissions.** Add `User.Read`, `Chat.Read`,
   `Team.ReadBasic.All` and `Channel.ReadBasic.All`. Each user can consent to these for themselves. If your
   organisation blocks user consent, an administrator clicks **Grant admin consent** once.
5. Optional, so people can also include **team channel messages**: add `ChannelMessage.Read.All` (delegated). An
   administrator must click **Grant admin consent for <tenant>**. Users then use *My Microsoft Teams → Enable channel
   messages*.
6. Put the values in `.env` next to `docker-compose.yml`:

   ```ini
   NEXSIGHT_MS_TENANT_ID=<Directory (tenant) ID>
   NEXSIGHT_MS_CLIENT_ID=<Application (client) ID>
   NEXSIGHT_MS_CLIENT_SECRET=<secret Value>
   NEXSIGHT_TOKEN_ENCRYPTION_KEY=<python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())">
   NEXSIGHT_BOOTSTRAP_ADMIN_EMAILS=you@your-institution.edu   # becomes IT administrator on first sign-in
   ```

7. Restart with `docker compose up -d --build`, open <http://localhost:8080> and choose **New here? Get started**.

**What happens:** the person answers a few questions about their institution, position and what they handle.
These answers stay in their browser until sign-in. They then click **Sign in with Microsoft & connect Teams**.
Microsoft verifies them on its own page and asks them to allow the read-only permissions above.

After that, NexSight:

- saves their profile;
- stores their Microsoft token cache, encrypted;
- creates a personal source; and
- synchronises their chats. It covers the last `NEXSIGHT_INITIAL_SYNC_DAYS` days, then keeps going every
  `NEXSIGHT_SYNC_INTERVAL_MINUTES`.

Only that person can read those conversations in NexSight. The self-described profile shapes their own view
(subjects, areas of responsibility). **It never grants an institutional role.** Roles come only from Entra app roles,
group mappings or an administrator (section 2).

Common sign-in errors are explained on the page: AADSTS65001 means admin consent is required; AADSTS50011 means the
redirect URI doesn't match.

> **Verify against current Microsoft documentation.** Microsoft changes Teams API licensing and approval
> requirements from time to time. The permissions below are those of the Graph **v1.0** endpoints NexSight
> calls. Check Microsoft Learn for the current consent, protected-API and billing requirements before going live.

## 1. Register the application

In the Entra admin center go to **App registrations → New registration**:

| Setting | Value |
|---|---|
| Supported account types | *Accounts in this organizational directory only* (single tenant, recommended) |
| Redirect URI (Web) | `https://<your-host>/api/auth/callback`, exactly `NEXSIGHT_PUBLIC_API_URL + /api/auth/callback` |

Then:

- **Certificates & secrets:** create a client secret and store it as `NEXSIGHT_MS_CLIENT_SECRET`, in a secret
  manager rather than a file. A certificate credential is preferable in production.
- **Overview:** copy the *Directory (tenant) ID* to `NEXSIGHT_MS_TENANT_ID` and the *Application (client) ID* to
  `NEXSIGHT_MS_CLIENT_ID`.
- `NEXSIGHT_MS_ALLOWED_TENANT_IDS`: leave it empty for single-tenant use. NexSight rejects tokens whose `tid` is not
  allowed, and audits the attempt.

Sign-in uses the authorization-code flow with PKCE through MSAL. The flow state is kept in an encrypted,
short-lived, HttpOnly cookie. NexSight never sees passwords.

## 2. App roles (how identities become NexSight roles)

Under **App roles**, create one role per institutional responsibility. *Allowed member types* is **Users/Groups**,
and the **Value** must match the table:

| Display name | Value | NexSight role | Default scope |
|---|---|---|---|
| Principal | `NexSight.Principal` | principal | institution |
| Director | `NexSight.Director` | director | institution |
| Dean | `NexSight.Dean` | dean | division (assign divisions via group mapping or admin) |
| Head of Department | `NexSight.HOD` | hod | department (assign the department via group mapping or admin) |
| Academic Coordinator | `NexSight.Coordinator` | coordinator | department(s) |
| Faculty | `NexSight.Faculty` | teacher | own classes |
| Administrative Officer | `NexSight.AdminOfficer` | admin_officer | operational issues |
| Student Welfare Officer | `NexSight.Welfare` | welfare_officer | welfare signals + conduct review |
| IT Administrator | `NexSight.ITAdmin` | it_admin | platform administration |

Assign users or groups to these roles under **Enterprise applications → NexSight → Users and groups**. Assigning
a role through a group requires Entra ID P1 or higher. Values are editable in **Administration → Roles &
capabilities**, as is each role's capability set.

Manifest fragment (generate a fresh GUID for each `id`):

```json
"appRoles": [
  { "allowedMemberTypes": ["User"], "displayName": "Head of Department", "value": "NexSight.HOD",
    "description": "Department-level intelligence for assigned departments", "isEnabled": true,
    "id": "<new-guid>" }
]
```

### Department and division scope via security groups

App roles say *what* someone is; department scope says *where*. Two ways to provide it:

1. **Group mappings (recommended).** Under **Token configuration → Add groups claim**, choose *Security
   groups* and emit the *Group ID*. Then, in NexSight under **Administration → Group mappings**, map each group's
   object ID to a role, a department or division, and a relation (head, member, coordinator or welfare). For
   example, *"CSE-HOD" group → Head of Department, CSE, head*.
2. **Administrator assignment.** Under **Administration → Users & roles**, assign departments and divisions
   directly. These assignments are audited.

**Group overage:** if a user is in more groups than fit in the token (200 for JWT), Entra omits the `groups`
claim. NexSight then reads `GET /me/transitiveMemberOf/microsoft.graph.group` with the delegated
`GroupMember.Read.All` permission.

Entra-derived roles are rebuilt at every sign-in, so removing someone from a role or group in Entra removes their
access in NexSight at their next sign-in. Sessions last `NEXSIGHT_SESSION_TTL_HOURS`, 10 by default. A signed-in
user with no resolvable role is *unverified* and sees no institutional data.

## 3. API permissions

### Delegated (on behalf of the signed-in user)

| Permission | Used for | Admin consent |
|---|---|---|
| `openid`, `profile`, `offline_access`, `User.Read` | Sign-in, profile | No |
| `Chat.Read`, `Team.ReadBasic.All`, `Channel.ReadBasic.All` | **Connect my Teams** (`intent=connect`): the person's own chats and the teams they belong to | No (unless user consent is disabled) |
| `GroupMember.Read.All` | Group-overage fallback | **Yes** |
| `Team.ReadBasic.All`, `Channel.ReadBasic.All` | Listing joined Teams and channels to connect | No |
| `ChannelMessage.Read.All` | Delegated channel-message sync (the user's own Teams) | **Yes** |
| `Chat.Read` | The signed-in owner's **own** chats (chat sources are delegated-only by design) | No |
| `OnlineMeetingTranscript.Read.All` | Transcripts of meetings the signed-in user organised | **Yes** |

Scopes are requested incrementally:

| Intent | Requests | Who uses it |
|---|---|---|
| `signin` | `User.Read` | Returning users |
| `connect` | `User.Read` plus the person's own chats and teams | Each person, from the get-started wizard |
| `channels` | `connect` plus `ChannelMessage.Read.All` and `TeamMember.Read.All` | Each person, after admin consent |
| `sync` | Administrator source scopes | Administrators connecting delegated sources |

### Application (daemon, organisation-wide sources)

| Permission | Used for |
|---|---|
| `Team.ReadBasic.All` (or `Group.Read.All`) | Discovering Teams to connect |
| `Channel.ReadBasic.All` | Listing channels |
| `TeamMember.Read.All` | Team membership (drives raw-message visibility) |
| `ChannelMember.Read.All` | Private/shared channel membership |
| `ChannelMessage.Read.All` | Channel messages and replies, delta, change notifications |
| `OnlineMeetingTranscript.Read.All` | Organisation meeting transcripts (needs an application access policy, below) |

All application permissions require **tenant admin consent**. NexSight provides the consent link at
**Administration → Data sources** via `/api/auth/admin-consent-url`, which uses the
`https://login.microsoftonline.com/{tenant}/v2.0/adminconsent` endpoint.

NexSight deliberately does **not** request `Chat.Read.All` (application). Reading every chat in the tenant is not
needed, and it conflicts with the principle that private conversations stay private.

### Protected APIs, licensing and metering

- Microsoft classifies application access to Teams messages (`ChannelMessage.Read.All`, `Chat.Read.All`, etc.)
  as **protected APIs**. Microsoft may require you to request access (the *Teams protected API* request
  process) before application-permission calls succeed. Until then they return 403, which NexSight shows as
  *needs consent* on the source with the Graph error text.
- Some Teams message APIs are **metered** or require specific licences, notably the export APIs and certain
  change-notification scenarios. NexSight uses the standard per-channel `messages/delta` and `replies` endpoints,
  not the export APIs. Confirm whether your tenant's usage incurs charges, and which licences your users
  require, in the current Microsoft documentation.
- **Application access policy for transcripts:** application access to online meetings and transcripts
  requires an administrator to create and grant a Teams application access policy for the app, e.g.
  `New-CsApplicationAccessPolicy -Identity NexSight-Policy -AppIds "<client-id>"` then
  `Grant-CsApplicationAccessPolicy`, globally or per user.

## 4. Connecting sources

Under **Administration → Data sources → Connect source**:

| Content | Access | What is read |
|---|---|---|
| Team channels | Application (organisation-wide) or Delegated (your joined Teams) | Selected Teams' channels, messages, replies and membership |
| Chats | Delegated only | Your own group chats; 1:1 chats only if enabled in the source config (`chat_types`) |
| Meeting transcripts | Delegated or Application | Transcripts of the owner's or policy-covered meetings |

After connecting:

1. Map each Team to a department (`department_map` in the source config, or per conversation).
2. Set each conversation's **policy** under **Administration → Data sources → Conversations**:
   - `members`: only Microsoft-authorised members can read raw text in NexSight (default).
   - `members_and_scope`: leaders whose scope covers the department may also read. This applies only to
     standard channels synced with application access.
   - `insights_only`: nobody reads raw text in NexSight; it only feeds aggregates. Recommended for student
     group chats.
3. Set each conversation's audience (student class, faculty, leadership or mixed). This sharpens classification.

The first sync reads only the last `NEXSIGHT_INITIAL_SYNC_DAYS` (60 by default); it never downloads the full
history. Later runs are incremental.

## 5. Change notifications (optional, near-real-time)

NexSight subscribes to `/teams/{team-id}/channels/{channel-id}/messages` for every synced channel:

- `changeType: created,updated,deleted` and **`includeResourceData: false`**. No encryption certificate is
  needed; notifications only trigger a delta sync.
- Expiration is `NEXSIGHT_GRAPH_SUBSCRIPTION_MINUTES`, 55 by default. Chat-message subscriptions are capped at
  about an hour, and the beat task renews them every 20 minutes.
- `notificationUrl` is `NEXSIGHT_PUBLIC_API_URL/api/graph/notifications`. It must be publicly reachable over
  HTTPS with a valid certificate; Microsoft cannot reach `localhost`. NexSight skips subscriptions when the
  public URL is not HTTPS.
- Validation: the endpoint echoes `validationToken` as `text/plain` within the required time.
- Authenticity: every notification's `clientState` is compared in constant time with
  `NEXSIGHT_GRAPH_WEBHOOK_CLIENT_STATE`, and mismatches are ignored. Notifications for the same source are
  coalesced into one sync.
- `/api/graph/lifecycle` handles lifecycle notifications (reauthorisation and missed events) by triggering
  renewal.

Without public HTTPS, scheduled sync every `NEXSIGHT_SYNC_INTERVAL_MINUTES` (15 by default) keeps data current.

## 6. Verification checklist

1. `GET /api/auth/config` reports `microsoft_configured: true`.
2. Sign in as a test user assigned `NexSight.Faculty`. Their Overview should be the faculty workspace, and
   **Settings → Why you see what you see** should list the role with source *Entra app role*.
3. Connect one Team (channels, application) and run **Sync now**. The run log should show the channels scanned
   and the new-message counts. A 403 marks the source *needs consent* and quotes the missing permission.
4. Check that a teacher who is not a member of a private channel cannot open it in **Conversations**, and that
   evidence from it appears only as a redacted item.
5. Remove the test user's app role in Entra and sign in again. They should become *unverified*.
