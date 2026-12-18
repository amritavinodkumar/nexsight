"""Microsoft Graph synchronisation against a mocked Graph API (no network, no fabricated live data)."""
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func, delete
from app.core import models as m
from app.graph.client import GraphClient, GraphError
from app.graph.sync import TeamsSync, parse_vtt

BASE = "https://graph.microsoft.com/v1.0"
STUDENT = {"id": "oid-stu-1", "displayName": "Test Student"}
TEACHER = {"id": "oid-tch-1", "displayName": "Test Teacher"}


def msg(mid, text, sender=STUDENT, created="2026-12-10T10:00:00Z", **extra):
    return {"id": mid, "messageType": "message", "createdDateTime": created, "from": {"user": sender},
            "body": {"contentType": "html", "content": f"<p>{text}</p>"}, "webUrl": f"https://teams.microsoft.com/l/message/{mid}",
            **extra}


class FakeGraph:
    """Stateful fake for one team with one standard channel; records every request."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.round = 0
        self.throttle_once = True

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        p = req.url.path.replace("/v1.0", "")
        if p == "/teams/T1":
            return httpx.Response(200, json={"id": "T1", "displayName": "Test Dept Team"})
        if p == "/teams/T1/channels":
            return httpx.Response(200, json={"value": [{"id": "C1", "displayName": "General", "membershipType": "standard"}]})
        if p == "/teams/T1/members":
            if self.throttle_once:
                self.throttle_once = False
                return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": {"code": "TooManyRequests"}})
            return httpx.Response(200, json={"value": [
                {"userId": STUDENT["id"], "displayName": STUDENT["displayName"], "email": "stu1@students.nexsight-demo.edu", "roles": []},
                {"userId": TEACHER["id"], "displayName": TEACHER["displayName"], "email": "tch1@nexsight-demo.edu", "roles": ["owner"]}]})
        if p == "/teams/T1/channels/C1/messages/delta":
            if "skiptoken" in str(req.url):  # page 2 of the initial round
                return httpx.Response(200, json={"value": [msg("M2", "Is the lab record due on Friday?")],
                                                 "@odata.deltaLink": f"{BASE}/teams/T1/channels/C1/messages/delta?$deltatoken=D1"})
            if "deltatoken=D1" in str(req.url):  # incremental round: one edit, one new message
                return httpx.Response(200, json={"value": [
                    msg("M1", "The projector in room 204 is still not working (edited)", lastEditedDateTime="2026-12-11T09:00:00Z"),
                    msg("M3", "Wi-Fi in Lab 3 keeps dropping", created="2026-12-11T10:00:00Z")],
                    "@odata.deltaLink": f"{BASE}/teams/T1/channels/C1/messages/delta?$deltatoken=D2"})
            assert "lastModifiedDateTime gt" in str(req.url.params.get("$filter")), "initial sync must be time-bounded"
            return httpx.Response(200, json={"value": [msg("M1", "The projector in room 204 is not working"),
                                                       {"id": "SYS", "messageType": "systemEventMessage", "createdDateTime": "2026-12-10T09:00:00Z"}],
                                             "@odata.nextLink": f"{BASE}/teams/T1/channels/C1/messages/delta?$skiptoken=S1"})
        if p.endswith("/replies"):
            if p == "/teams/T1/channels/C1/messages/M2/replies":
                return httpx.Response(200, json={"value": [msg("R1", "Yes, Friday 5pm, submit on Teams.", sender=TEACHER,
                                                               created="2026-12-10T11:00:00Z")]})
            return httpx.Response(200, json={"value": []})
        return httpx.Response(404, json={"error": {"code": "NotFound", "message": p}})


@pytest.fixture()
def source(db):
    src = m.DataSource(name="Test live source", kind="teams_channels", mode="application", is_demo=False,
                       config={"team_ids": ["T1"], "department_map": {"T1": "CSE"}})
    db.add(src)
    db.commit()
    yield src
    convs = db.scalars(select(m.Conversation.id).where(m.Conversation.data_source_id == src.id)).all()
    db.execute(delete(m.MessageInsight).where(m.MessageInsight.message_id.in_(
        select(m.Message.id).where(m.Message.conversation_id.in_(convs)))))
    db.execute(delete(m.StudentQuery).where(m.StudentQuery.conversation_id.in_(convs)))
    db.execute(delete(m.Message).where(m.Message.conversation_id.in_(convs)))
    db.execute(delete(m.ConversationMember).where(m.ConversationMember.conversation_id.in_(convs)))
    db.execute(delete(m.Conversation).where(m.Conversation.id.in_(convs)))
    db.execute(delete(m.SyncRun).where(m.SyncRun.data_source_id == src.id))
    db.execute(delete(m.Team).where(m.Team.data_source_id == src.id))
    db.delete(src)
    db.commit()


def client(fake):
    sleeps = []
    return GraphClient(lambda: "test-token", transport=httpx.MockTransport(fake), base=BASE, sleep=sleeps.append), sleeps


def count_msgs(db, src):
    return db.scalar(select(func.count(m.Message.id)).join(m.Conversation).where(m.Conversation.data_source_id == src.id))


def test_initial_then_incremental_sync(db, source):
    fake = FakeGraph()
    g, sleeps = client(fake)
    run = TeamsSync(db, source, g, "manual").execute()
    assert run.status == "success", run.error
    assert sleeps == [1.0], "429 must honour Retry-After"
    assert run.messages_new == 3  # M1, M2 and reply R1; system event skipped
    assert count_msgs(db, source) == 3
    conv = db.scalar(select(m.Conversation).where(m.Conversation.data_source_id == source.id))
    assert conv.delta_link.endswith("D1") and conv.is_demo is False
    assert conv.department_id == db.scalar(select(m.Department.id).where(m.Department.code == "CSE"))
    members = db.scalars(select(m.ConversationMember).where(m.ConversationMember.conversation_id == conv.id)).all()
    assert len(members) == 2
    reply = db.scalar(select(m.Message).where(m.Message.graph_id == f"{conv.graph_id}|R1"))
    assert reply.parent_id == db.scalar(select(m.Message.id).where(m.Message.graph_id == f"{conv.graph_id}|M2"))
    assert all(r.headers["authorization"] == "Bearer test-token" for r in fake.requests)

    # incremental round uses the stored deltaLink: no duplicate rows, edits are applied
    run2 = TeamsSync(db, source, client(fake)[0], "scheduled").execute()
    assert run2.messages_new == 1 and run2.messages_updated == 1
    assert count_msgs(db, source) == 4
    edited = db.scalar(select(m.Message).where(m.Message.graph_id == f"{conv.graph_id}|M1"))
    assert "edited" in edited.body_text and edited.edited_at is not None
    assert db.get(m.Conversation, conv.id).delta_link.endswith("D2")

    # re-running the same round yields only unchanged/skipped
    conv.delta_link = f"{BASE}/teams/T1/channels/C1/messages/delta?$deltatoken=D1"
    db.commit()
    run3 = TeamsSync(db, source, client(fake)[0], "manual").execute()
    assert run3.messages_new == 0 and count_msgs(db, source) == 4


def test_permission_error_marks_source_needs_consent(db, source):
    def deny(req):
        return httpx.Response(403, json={"error": {"code": "Forbidden", "message": "Missing role ChannelMessage.Read.All"}})
    g, _ = client(deny)
    run = TeamsSync(db, source, g).execute()
    assert run.status == "partial" and run.messages_new == 0
    assert any("Missing role" in str(entry) for entry in run.log)


def test_throttle_retries_exhausted():
    def always_429(req):
        return httpx.Response(429, headers={"Retry-After": "0"})
    g = GraphClient(lambda: "t", transport=httpx.MockTransport(always_429), base=BASE, max_retries=2, sleep=lambda s: None)
    with pytest.raises(GraphError):
        g.get("/me")
    assert g.calls == 3


def test_paging_follows_next_links():
    pages = {"/v1.0/x": {"value": [1, 2], "@odata.nextLink": f"{BASE}/x?p=2"}}

    def h(req):
        if "p=2" in str(req.url):
            return httpx.Response(200, json={"value": [3]})
        return httpx.Response(200, json=pages[req.url.path])
    g = GraphClient(lambda: "t", transport=httpx.MockTransport(h), base=BASE)
    assert list(g.paged("/x")) == [1, 2, 3]


def test_parse_vtt():
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<v Dr. Meera Iyer>The lab will be closed tomorrow.</v>\n\n" \
          "00:00:04.000 --> 00:00:06.000\n<v Student One>Will the\nquiz move?</v>"
    assert parse_vtt(vtt) == [("Dr. Meera Iyer", "The lab will be closed tomorrow."), ("Student One", "Will the quiz move?")]


def test_webhook_validation_and_client_state(app, monkeypatch):
    c = TestClient(app)
    r = c.post("/api/graph/notifications?validationToken=abc%20123")
    assert r.status_code == 200 and r.text == "abc 123" and r.headers["content-type"].startswith("text/plain")
    dispatched = []
    import app.tasks as tasks
    monkeypatch.setattr(tasks, "dispatch", lambda *a: dispatched.append(a))
    bad = c.post("/api/graph/notifications", json={"value": [{"subscriptionId": "s", "clientState": "forged"}]})
    assert bad.status_code == 202 and dispatched == []
    r = c.post("/api/graph/lifecycle?validationToken=xyz")
    assert r.text == "xyz"
