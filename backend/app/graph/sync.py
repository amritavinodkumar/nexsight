"""Teams synchronisation.

Supported (Microsoft Graph v1.0):
  channels      GET /teams/{id}/channels                                 Channel.ReadBasic.All
  members       GET /teams/{id}/members | /channels/{id}/members         TeamMember.Read.All / ChannelMember.Read.All
  messages      GET /teams/{id}/channels/{id}/messages/delta             ChannelMessage.Read.All (admin consent)
  replies       GET /teams/{id}/channels/{id}/messages/{id}/replies      ChannelMessage.Read.All
  chats         GET /me/chats?$expand=members                            Chat.ReadBasic / Chat.Read (delegated)
  chat messages GET /chats/{id}/messages (filter lastModifiedDateTime)   Chat.Read (delegated, own chats only)
  transcripts   GET /users/{id}/onlineMeetings/getAllTranscripts(...)    OnlineMeetingTranscript.Read.All
  joined teams  GET /me/joinedTeams                                      Team.ReadBasic.All (delegated)

Source kinds: teams_channels (administrator-chosen teams), chats, meeting_transcripts, and personal (one person's
own chats plus the channels of the teams they belong to, using only the scopes that person consented to).
See docs/MICROSOFT_INTEGRATION.md for consent, licensing and protected-API requirements.

Duplicate prevention: Message.graph_id is unique ("<conversation graph id>|<message id>"); upserts update edits and
mark deletions. Incremental: channel delta links / chat watermarks are stored on Conversation.delta_link.
"""
from __future__ import annotations
import re
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core import models as m
from ..core.config import get_settings
from ..ai.text import html_to_text
from .client import GraphClient, GraphError


def _dt(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class SyncLog:
    def __init__(self, db: Session, run: m.SyncRun):
        self.db, self.run = db, run

    def __call__(self, level: str, msg: str, **kw):
        self.run.log = (self.run.log or []) + [{"at": m.utcnow().isoformat(), "level": level, "msg": msg, **kw}][-200:]


class TeamsSync:
    def __init__(self, db: Session, source: m.DataSource, client: GraphClient, trigger: str = "manual"):
        self.db, self.source, self.g = db, source, client
        self.settings = get_settings()
        self.student_re = re.compile(self.settings.student_upn_regex, re.I)
        self.run = m.SyncRun(data_source_id=source.id, trigger=trigger)
        db.add(self.run)
        db.flush()
        self.log = SyncLog(db, self.run)
        self.depts = {d.code: d.id for d in db.scalars(select(m.Department))}
        self.users_by_oid = {u.entra_oid: u for u in db.scalars(select(m.User).where(m.User.entra_oid.isnot(None)))}

    # ------------------------------------------------------------------ people
    def user_for(self, oid: str | None, name: str | None, email: str | None = None) -> m.User | None:
        if not oid:
            return None
        u = self.users_by_oid.get(oid)
        if u:
            return u
        email = (email or f"{oid}@unknown.invalid").lower()
        u = self.db.scalar(select(m.User).where(m.User.email == email))
        if not u:
            utype = "student" if self.student_re.search(email) else "unknown"
            u = m.User(entra_oid=oid, email=email, display_name=name or email, user_type=utype)
            self.db.add(u)
            self.db.flush()
        else:
            u.entra_oid = u.entra_oid or oid
        self.users_by_oid[oid] = u
        return u

    def sender_type(self, u: m.User | None) -> str:
        if not u:
            return "unknown"
        if u.user_type == "staff" or u.roles:
            return "faculty"
        return "student" if u.user_type == "student" else "unknown"

    def set_members(self, conv: m.Conversation, members: list[dict]) -> None:
        current = {cm.user_id: cm for cm in self.db.scalars(select(m.ConversationMember).where(
            m.ConversationMember.conversation_id == conv.id))}
        seen = set()
        for mem in members:
            u = self.user_for(mem.get("userId"), mem.get("displayName"), mem.get("email"))
            if not u:
                continue
            seen.add(u.id)
            role = "owner" if "owner" in (mem.get("roles") or []) else "member"
            if u.id not in current:
                self.db.add(m.ConversationMember(conversation_id=conv.id, user_id=u.id, role=role, source="graph"))
            else:
                current[u.id].role = role
        for uid, cm in current.items():  # membership removed in Teams -> access removed in NexSight
            if uid not in seen and cm.source == "graph":
                self.db.delete(cm)

    def ensure_owner_member(self, conv: m.Conversation) -> None:
        """Personal sources only list channels the signed-in owner can access, so the owner is a member even when
        the member list itself can't be read (TeamMember.Read.All needs administrator consent)."""
        owner = self.source.owner_user_id
        self.db.flush()  # memberships just added by set_members must be visible to the check below
        if owner and not self.db.scalar(select(m.ConversationMember).where(
                m.ConversationMember.conversation_id == conv.id, m.ConversationMember.user_id == owner)):
            self.db.add(m.ConversationMember(conversation_id=conv.id, user_id=owner, role="member", source="self"))
            self.db.flush()

    # ------------------------------------------------------------------ messages
    def upsert(self, conv: m.Conversation, item: dict, parent: m.Message | None = None) -> str:
        if item.get("messageType") not in (None, "message"):
            return "skipped"  # system events (member added, etc.)
        gid = f"{conv.graph_id}|{item['id']}"
        existing = self.db.scalar(select(m.Message).where(m.Message.graph_id == gid))
        frm = (item.get("from") or {}).get("user") or {}
        sender = self.user_for(frm.get("id"), frm.get("displayName"))
        body = item.get("body") or {}
        text = html_to_text(body.get("content", "")) if body.get("contentType") == "html" else body.get("content", "")
        mentions = []
        for mn in item.get("mentions") or []:
            mu = (mn.get("mentioned") or {}).get("user")
            if mu and mu.get("id"):
                u = self.user_for(mu["id"], mu.get("displayName"))
                if u:
                    mentions.append(u.id)
        deleted = bool(item.get("deletedDateTime"))
        edited = _dt(item.get("lastEditedDateTime"))
        if existing:
            if existing.deleted == deleted and existing.body_text == text:
                return "unchanged"
            existing.body_text, existing.deleted, existing.mentions = text, deleted, mentions
            existing.edited_at = edited or m.utcnow()
            return "updated"
        self.db.add(m.Message(graph_id=gid, conversation_id=conv.id, parent_id=parent.id if parent else None,
                              sender_user_id=sender.id if sender else None,
                              sender_name=(frm.get("displayName") or (item.get("from") or {}).get("application", {})
                                           .get("displayName") or "Unknown"),
                              sender_type=self.sender_type(sender), body_text=text,
                              created_at=_dt(item["createdDateTime"]), edited_at=edited, deleted=deleted,
                              web_url=item.get("webUrl"), mentions=mentions, is_demo=False))
        self.db.flush()
        return "new"

    def _count(self, outcome: str):
        if outcome == "new":
            self.run.messages_new += 1
        elif outcome == "updated":
            self.run.messages_updated += 1
        else:
            self.run.messages_skipped += 1

    # ------------------------------------------------------------------ channels
    def sync_team(self, team_gid: str) -> None:
        cfg = self.source.config or {}
        info = self.g.get(f"/teams/{team_gid}", **{"$select": "id,displayName"})
        dept_code = (cfg.get("department_map") or {}).get(team_gid)
        team = self.db.scalar(select(m.Team).where(m.Team.graph_id == team_gid))
        if not team:
            team = m.Team(graph_id=team_gid, name=info["displayName"], data_source_id=self.source.id)
            self.db.add(team)
        team.name, team.department_id = info["displayName"], self.depts.get(dept_code)
        self.db.flush()
        team_members = None
        for ch in self.g.paged(f"/teams/{team_gid}/channels"):
            conv_gid = f"teams/{team_gid}/channels/{ch['id']}"
            conv = self.db.scalar(select(m.Conversation).where(m.Conversation.graph_id == conv_gid))
            if not conv:
                name = ch["displayName"]
                audience = "faculty" if re.search(r"faculty|staff|hod", name, re.I) else "mixed"
                conv = m.Conversation(graph_id=conv_gid, name=f"{team.name} · {name}", kind="channel",
                                      audience=audience, policy=cfg.get("default_policy", "members"),
                                      data_source_id=self.source.id)
                self.db.add(conv)
            conv.team_id, conv.department_id = team.id, conv.department_id or team.department_id
            conv.membership_type, conv.web_url = ch.get("membershipType", "standard"), ch.get("webUrl")
            self.db.flush()
            if not conv.sync_enabled:
                continue
            # Microsoft-authorised membership (drives raw-message visibility in NexSight)
            try:
                if conv.membership_type == "standard":
                    if team_members is None:
                        team_members = list(self.g.paged(f"/teams/{team_gid}/members"))
                    self.set_members(conv, team_members)
                else:
                    self.set_members(conv, list(self.g.paged(f"/teams/{team_gid}/channels/{ch['id']}/members")))
            except GraphError as e:
                self.log("warn", f"members unavailable for {conv.name}: {e}")
            if self.source.kind == "personal":
                self.ensure_owner_member(conv)
            self.sync_channel_messages(conv, team_gid, ch["id"])
            self.run.conversations_scanned += 1

    def sync_channel_messages(self, conv: m.Conversation, team_gid: str, ch_gid: str) -> None:
        base = f"/teams/{team_gid}/channels/{ch_gid}/messages"
        if conv.delta_link:
            items, link = self.g.delta(conv.delta_link)
        else:  # initial sync limited to a recent window: never the entire history
            since = (m.utcnow() - timedelta(days=self.settings.initial_sync_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            items, link = self.g.delta(base + "/delta", **{"$filter": f"lastModifiedDateTime gt {since}", "$top": 50})
        changed_roots = []
        for it in items:
            out = self.upsert(conv, it)
            self._count(out)
            changed_roots.append(it["id"])
        # Replies: refresh for changed roots and for recently active threads (bounded).
        cutoff = m.utcnow() - timedelta(days=self.settings.reply_refresh_days)
        recent = self.db.scalars(select(m.Message.graph_id).where(
            m.Message.conversation_id == conv.id, m.Message.parent_id.is_(None),
            m.Message.created_at >= cutoff).limit(200)).all()
        roots = set(changed_roots) | {g.split("|", 1)[1] for g in recent}
        for rid in roots:
            parent = self.db.scalar(select(m.Message).where(m.Message.graph_id == f"{conv.graph_id}|{rid}"))
            if not parent:
                continue
            try:
                for rep in self.g.paged(f"{base}/{rid}/replies", **{"$top": 50}):
                    self._count(self.upsert(conv, rep, parent=parent))
            except GraphError as e:
                self.log("warn", f"replies failed for {rid}: {e.code}")
        conv.delta_link = link or conv.delta_link
        conv.last_synced_at = m.utcnow()

    # ------------------------------------------------------------------ chats (delegated: user's own chats only)
    def sync_chats(self) -> None:
        cfg = self.source.config or {}
        allowed_types = set(cfg.get("chat_types", ["group"]))  # 1:1 chats are opt-in
        for ch in self.g.paged("/me/chats", **{"$expand": "members", "$top": 50}):
            ctype = ch.get("chatType")  # oneOnOne | group | meeting
            if ctype not in allowed_types:
                continue
            conv_gid = f"chats/{ch['id']}"
            conv = self.db.scalar(select(m.Conversation).where(m.Conversation.graph_id == conv_gid))
            if not conv:
                conv = m.Conversation(graph_id=conv_gid, name=ch.get("topic") or "Chat",
                                      kind={"oneOnOne": "one_on_one", "group": "group_chat"}.get(ctype, "meeting"),
                                      audience="mixed", policy=cfg.get("default_policy", "members"),
                                      data_source_id=self.source.id, web_url=ch.get("webUrl"),
                                      department_id=self.depts.get(cfg.get("department")))
                self.db.add(conv)
                self.db.flush()
            if not ch.get("topic"):  # untitled chats (all 1:1s) are named after their members, as Teams shows them
                names = [x.get("displayName") for x in ch.get("members", []) if x.get("displayName")]
                if names:
                    conv.name = ", ".join(names)[:255]
            self.set_members(conv, ch.get("members", []))
            if self.source.kind == "personal":  # /me/chats lists only chats the owner is in
                self.ensure_owner_member(conv)
            watermark = _dt(conv.delta_link.split("watermark:")[1]) if (conv.delta_link or "").startswith("watermark:") \
                else m.utcnow() - timedelta(days=self.settings.initial_sync_days)
            newest = watermark
            params = {"$top": 50, "$orderby": "lastModifiedDateTime desc",
                      "$filter": f"lastModifiedDateTime gt {watermark.strftime('%Y-%m-%dT%H:%M:%SZ')}"}
            for it in self.g.paged(f"/chats/{ch['id']}/messages", **params):
                self._count(self.upsert(conv, it))
                lm = _dt(it.get("lastModifiedDateTime"))
                newest = max(newest, lm) if lm else newest
            conv.delta_link = f"watermark:{newest.isoformat()}"
            conv.last_synced_at = m.utcnow()
            self.run.conversations_scanned += 1

    # ------------------------------------------------------------------ personal workspace
    def sync_personal(self) -> None:
        from ..services.personal import granted_scopes, CHANNEL_SCOPE
        scopes = granted_scopes(self.db, self.source.owner_user_id)
        cfg = self.source.config or {}
        if "Chat.Read" in scopes:
            self.source.config = {**cfg, "chat_types": cfg.get("chat_types", ["oneOnOne", "group", "meeting"])}
            self.sync_chats()
            self.db.commit()
        else:
            self.log("warn", "Chat access (Chat.Read) has not been granted; chats were not synchronised.")
        if not cfg.get("include_channels", True):
            return
        if CHANNEL_SCOPE not in scopes:
            self.log("info", "Team channel messages need ChannelMessage.Read.All, which requires your Microsoft 365 "
                             "administrator's consent. Only chats were synchronised.")
            return
        for team in self.g.paged("/me/joinedTeams", **{"$select": "id,displayName"}):
            try:
                self.sync_team(team["id"])
                self.db.commit()
            except GraphError as e:
                self.log("warn", f"team {team.get('displayName', team['id'])}: {e}")
                self.run.status = "partial"

    # ------------------------------------------------------------------ meeting transcripts
    def sync_transcripts(self, organizer_oid: str) -> None:
        start = (m.utcnow() - timedelta(days=self.settings.initial_sync_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        path = (f"/users/{organizer_oid}/onlineMeetings/getAllTranscripts(meetingOrganizerUserId='{organizer_oid}',"
                f"startDateTime={start})")
        for tr in self.g.paged(path):
            conv_gid = f"meetings/{tr['meetingId']}"
            conv = self.db.scalar(select(m.Conversation).where(m.Conversation.graph_id == conv_gid))
            if not conv:
                conv = m.Conversation(graph_id=conv_gid, name=f"Meeting transcript {tr.get('createdDateTime', '')[:10]}",
                                      kind="meeting", audience="mixed", policy="members", data_source_id=self.source.id)
                self.db.add(conv)
                self.db.flush()
            vtt = self.g.request("GET", f"/users/{organizer_oid}/onlineMeetings/{tr['meetingId']}/transcripts/"
                                        f"{tr['id']}/content", params={"$format": "text/vtt"}).text
            base_t = _dt(tr.get("createdDateTime")) or m.utcnow()
            for i, (speaker, text) in enumerate(parse_vtt(vtt)):
                self._count(self.upsert(conv, {"id": f"{tr['id']}:{i}", "messageType": "message",
                                               "createdDateTime": (base_t + timedelta(seconds=i)).isoformat(),
                                               "from": {"user": {"displayName": speaker}},
                                               "body": {"contentType": "text", "content": text}}))
            self.run.conversations_scanned += 1

    # ------------------------------------------------------------------ driver
    def execute(self) -> m.SyncRun:
        src = self.source
        src.status = "running"
        self.db.commit()
        try:
            if src.kind == "teams_channels":
                for team in (src.config or {}).get("team_ids", []):
                    try:
                        self.sync_team(team)
                        self.db.commit()
                    except GraphError as e:
                        self.log("error", f"team {team}: {e}")
                        self.run.status = "partial"
            elif src.kind == "chats":
                self.sync_chats()
            elif src.kind == "personal":
                self.sync_personal()
            elif src.kind == "meeting_transcripts":
                owner = self.db.get(m.User, src.owner_user_id)
                self.sync_transcripts(owner.entra_oid)
            self.run.status = "success" if self.run.status == "running" else self.run.status
            src.status, src.status_detail, src.last_synced_at = "idle", None, m.utcnow()
        except GraphError as e:
            self.run.status, self.run.error = "error", str(e)
            src.status = "needs_consent" if e.status in (401, 403) else "error"
            src.status_detail = str(e)
        except PermissionError as e:
            self.run.status, self.run.error = "error", str(e)
            src.status, src.status_detail = "needs_consent", str(e)
        self.run.finished_at = m.utcnow()
        self.log("info", "finished", new=self.run.messages_new, updated=self.run.messages_updated)
        self.db.commit()
        return self.run


def parse_vtt(vtt: str) -> list[tuple[str, str]]:
    out = []
    for block in vtt.split("\n\n"):
        mo = re.search(r"<v ([^>]+)>(.+?)(</v>|$)", block, re.S)
        if mo:
            out.append((mo.group(1).strip(), " ".join(mo.group(2).split())))
    return out


def client_for(db: Session, source: m.DataSource) -> GraphClient:
    from ..services import tokens
    s = get_settings()
    if source.mode == "application":
        return GraphClient(tokens.app_token)
    if source.kind == "personal":  # whatever the owner consented to (".default" = all granted delegated scopes)
        owner = source.owner_user_id
        return GraphClient(lambda: tokens.delegated_token(db, owner, [tokens.GRAPH_DEFAULT]))
    scopes = ["https://graph.microsoft.com/" + x for x in s.ms_sync_scopes.split()]
    owner = source.owner_user_id
    return GraphClient(lambda: tokens.delegated_token(db, owner, scopes))


def run_source(db: Session, source_id: int, trigger: str = "manual", client: GraphClient | None = None) -> dict:
    from ..ai.pipeline import process_pending
    src = db.get(m.DataSource, source_id)
    if not src or not src.enabled:
        return {"skipped": True}
    if src.is_demo:
        run = m.SyncRun(data_source_id=src.id, trigger=trigger, status="success", finished_at=m.utcnow(),
                        log=[{"at": m.utcnow().isoformat(), "level": "info",
                              "msg": "Demonstration source: no Microsoft call made; re-ran intelligence pipeline."}])
        db.add(run)
        src.last_synced_at = m.utcnow()
        stats = process_pending(db)
        db.commit()
        return {"run_id": run.id, "status": run.status, "pipeline": stats}
    run = TeamsSync(db, src, client or client_for(db, src), trigger).execute()
    stats = process_pending(db) if run.messages_new or run.messages_updated else {}
    return {"run_id": run.id, "status": run.status, "new": run.messages_new, "updated": run.messages_updated,
            "pipeline": stats}
