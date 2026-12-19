"""Personal workspace: a signed-in person connects their own Microsoft Teams (mocked Graph, no network)."""
import httpx
import pytest
from sqlalchemy import select, delete
from app.core import models as m
from app.core.crypto import encrypt
from app.graph.client import GraphClient
from app.graph.sync import run_source
from app.services import personal

BASE = "https://graph.microsoft.com/v1.0"
ME = {"id": "oid-personal-me", "displayName": "Personal Me"}
STU = {"id": "oid-personal-stu", "displayName": "Asha Student"}
COLLEAGUE = {"id": "oid-personal-col", "displayName": "Ravi Colleague"}


def msg(mid, text, sender, created):
    return {"id": mid, "messageType": "message", "createdDateTime": created, "lastModifiedDateTime": created,
            "from": {"user": sender}, "body": {"contentType": "text", "content": text},
            "webUrl": f"https://teams.microsoft.com/l/message/{mid}"}


def fake_graph(req: httpx.Request) -> httpx.Response:
    p = req.url.path.replace("/v1.0", "")
    if p == "/me/chats":
        mem = lambda u, e: {"userId": u["id"], "displayName": u["displayName"], "email": e}  # noqa: E731
        return httpx.Response(200, json={"value": [
            {"id": "pc1", "chatType": "oneOnOne", "topic": None,
             "members": [mem(ME, "personal.me@uni.example"), mem(STU, "asha@students.uni.example")]},
            {"id": "pc2", "chatType": "group", "topic": "Exam committee",
             "members": [mem(ME, "personal.me@uni.example"), mem(COLLEAGUE, "ravi@uni.example")]}]})
    if p == "/chats/pc1/messages":
        return httpx.Response(200, json={"value": [
            msg("q1", "Ma'am, can you please share the DBMS lab manual before Friday's practical?", STU,
                "2026-12-15T09:00:00Z")]})
    if p == "/chats/pc2/messages":
        return httpx.Response(200, json={"value": [
            msg("g1", "When is the internal exam timetable being published?", COLLEAGUE, "2026-12-15T10:00:00Z"),
            msg("g2", "I'll publish it tomorrow morning.", ME, "2026-12-15T11:00:00Z")]})
    return httpx.Response(404, json={"error": {"code": "NotFound", "message": p}})


@pytest.fixture()
def connected(db, login):
    s = login("unmapped")
    user = db.get(m.User, s.me["user"]["id"])
    old_oid, user.entra_oid = user.entra_oid, ME["id"]
    db.merge(m.TokenCache(user_id=user.id, encrypted=encrypt("{}"),
                          granted_scopes=["User.Read", "Chat.Read", "Team.ReadBasic.All", "Channel.ReadBasic.All"]))
    src = personal.ensure_personal_source(db, user)
    db.commit()
    g = GraphClient(lambda: "t", transport=httpx.MockTransport(fake_graph), base=BASE, sleep=lambda s: None)
    result = run_source(db, src.id, "manual", client=g)
    yield s, user, src, result
    db.expire_all()
    personal.disconnect(db, db.get(m.User, user.id), delete_data=True)
    db.execute(delete(m.PersonalItemState).where(m.PersonalItemState.user_id == user.id))
    db.execute(delete(m.SyncRun).where(m.SyncRun.data_source_id == src.id))
    db.execute(delete(m.DataSource).where(m.DataSource.id == src.id))
    db.execute(delete(m.UserProfile).where(m.UserProfile.user_id == user.id))
    db.get(m.User, user.id).entra_oid = old_oid
    db.commit()


def test_personal_sync_reads_own_chats_and_explains_channel_consent(db, connected):
    s, user, src, result = connected
    assert result["status"] == "success" and result["new"] == 3
    run = db.get(m.SyncRun, result["run_id"])
    assert any("administrator" in e["msg"] for e in run.log), "must say why channels were not synchronised"
    convs = db.scalars(select(m.Conversation).where(m.Conversation.data_source_id == src.id)).all()
    assert {c.graph_id for c in convs} == {"chats/pc1", "chats/pc2"}
    for c in convs:
        assert db.scalar(select(m.ConversationMember).where(m.ConversationMember.conversation_id == c.id,
                                                            m.ConversationMember.user_id == user.id))
    st = s.get("/api/me/teams").json()
    assert st["connected"] and st["chats_enabled"] and not st["channels_enabled"]


def test_personal_experience_and_capabilities(db, connected):
    s, *_ = connected
    me = s.get("/api/me").json()
    assert me["experience"] == "personal" and me["onboarding"]["teams_connected"]
    nav = {n["key"] for n in me["nav"]}
    assert {"conversations", "assistant", "teams"} <= nav
    assert "pulse" not in nav and "admin" not in nav, "self-connection never grants institutional views"
    d = s.get("/api/dashboard").json()
    assert d["experience"] == "personal" and d["data_mode"]["label"] in ("live", "mixed")


def test_waiting_for_me_and_item_state(db, connected):
    s, *_ = connected
    items = s.get("/api/me/waiting").json()["items"]
    texts = [i["text"] for i in items]
    assert any("DBMS lab manual" in t for t in texts), "unanswered student question must be waiting"
    assert not any("timetable" in t for t in texts), "a question I already replied to is not waiting"
    dbms = next(i for i in items if "DBMS" in i["text"])
    assert "Asha Student" in dbms["conversation"], "untitled 1:1 chats are named after their members"
    mid = dbms["message_id"]
    assert s.put(f"/api/me/waiting/{mid}", {"state": "handled"}).status_code == 200
    assert not any(i["message_id"] == mid for i in s.get("/api/me/waiting").json()["items"])
    assert s.put(f"/api/me/waiting/{mid}", {"state": "bogus"}).status_code == 400


def test_other_people_cannot_see_my_chats(db, connected, login):
    s, user, src, _ = connected
    cid = db.scalar(select(m.Conversation.id).where(m.Conversation.graph_id == "chats/pc1"))
    assert s.get(f"/api/conversations/{cid}/messages").status_code == 200
    for other in ("teacher", "hod_cse", "principal"):
        r = login(other).get(f"/api/conversations/{cid}/messages")
        assert r.status_code in (403, 404), f"{other} must not read another person's private chat"
    mid = db.scalar(select(m.Message.id).where(m.Message.conversation_id == cid))
    assert login("teacher").put(f"/api/me/waiting/{mid}", {"state": "handled"}).status_code == 404


def test_profile_is_validated_and_never_grants_roles(db, connected):
    s, user, *_ = connected
    bad = s.put("/api/me/profile", {"institution_name": "", "position": "x"})
    assert bad.status_code == 422
    r = s.put("/api/me/profile", {
        "institution_name": "Example University", "institution_type": "university", "position": "Principal",
        "department": "Computer Science", "responsibilities": ["teaching", "leadership", "superuser"],
        "audiences": ["students", "aliens"], "subjects": [{"subject": "DBMS", "class": "CSE 3A"}]})
    assert r.status_code == 200, r.text
    p = r.json()["profile"]
    assert p["responsibilities"] == ["teaching", "leadership"] and p["audiences"] == ["students"]
    me = s.get("/api/me").json()
    assert me["onboarding"]["profile_complete"] and me["experience"] == "personal" and me["roles"] == []
    items = s.get("/api/me/waiting").json()["items"]
    assert next(i for i in items if "DBMS" in i["text"])["matches_profile"]


def test_profile_and_teams_need_csrf(connected):
    s, *_ = connected
    assert s.c.put("/api/me/profile", json={"institution_name": "X U", "position": "Dean"}).status_code == 403
    assert s.c.delete("/api/me/teams").status_code == 403


def test_disconnect_with_delete_removes_data(db, connected):
    s, user, src, _ = connected
    r = s.c.delete("/api/me/teams?delete_data=true", headers=s.h)
    assert r.status_code == 200
    db.expire_all()
    assert not db.scalars(select(m.Conversation).where(m.Conversation.data_source_id == src.id)).all()
    assert db.get(m.TokenCache, user.id) is None
    assert s.get("/api/me").json()["onboarding"]["teams_connected"] is False
