"""Identity-aware access: each persona's effective scope is enforced server-side, at the query level."""
import pytest
from sqlalchemy import select
from app.core import models as m
from conftest import dept_id

NAV = lambda s: {n["key"] for n in s.me["nav"]}  # noqa: E731


def test_experiences_differ_by_identity(login):
    exp = {k: login(k).me["experience"] for k in
           ("principal", "dean", "hod_cse", "teacher", "welfare", "admin_officer", "it", "unmapped")}
    assert exp == {"principal": "institution", "dean": "division", "hod_cse": "department", "teacher": "teacher",
                   "welfare": "welfare", "admin_officer": "operations", "it": "it", "unmapped": "personal"}


def test_navigation_is_role_specific(login):
    assert "security" in NAV(login("principal")) and "admin" not in NAV(login("principal"))
    assert "admin" in NAV(login("it"))
    assert "security" not in NAV(login("hod_cse")) and "pulse" in NAV(login("hod_cse"))
    assert "pulse" not in NAV(login("teacher")) and "queries" in NAV(login("teacher"))
    assert "conversations" not in NAV(login("welfare"))
    assert NAV(login("unmapped")) == {"overview", "teams", "notifications", "settings"}


def test_unmapped_user_gets_no_institutional_data(login):
    s = login("unmapped")
    assert s.get("/api/issues").status_code == 403
    assert s.get("/api/analytics").status_code in (403, 200)
    if s.get("/api/analytics").status_code == 200:
        assert not s.get("/api/analytics").json().get("categories")
    assert s.post("/api/assistant", {"question": "What are the main concerns?"}).status_code == 403


def test_hod_scope_is_their_department_only(login, db):
    s = login("hod_cse")
    assert s.me["scope"]["department_ids"] == [dept_id(db, "CSE")]
    issues = s.get("/api/issues").json()
    items = issues["items"] if isinstance(issues, dict) else issues
    assert items and all(i["department"] in ("CSE", None) for i in items)
    assert s.get("/api/departments/ECE").status_code == 404
    assert s.get("/api/departments/CSE").status_code == 200


def test_hod_cannot_read_private_conversations_they_are_not_in(login, db):
    """HOD does not automatically read every conversation in their department (e.g. student group chats)."""
    s = login("hod_cse")
    cse = dept_id(db, "CSE")
    private = db.scalars(select(m.Conversation).where(m.Conversation.department_id == cse,
                                                      m.Conversation.policy == "insights_only")).all()
    assert private, "seed should contain insights-only student group chats"
    for c in private:
        assert s.get(f"/api/conversations/{c.id}/messages").status_code in (403, 404)


def test_teacher_reads_only_own_conversations(login, db):
    s = login("teacher")
    readable = {c["id"] for c in s.get("/api/conversations").json()}
    member = set(db.scalars(select(m.ConversationMember.conversation_id).where(
        m.ConversationMember.user_id == s.me["user"]["id"])))
    assert readable and readable <= member
    other = db.scalars(select(m.Conversation).where(m.Conversation.department_id == dept_id(db, "ECE"))).first()
    assert s.get(f"/api/conversations/{other.id}/messages").status_code in (403, 404)


def test_teacher_queries_are_their_own(login):
    s = login("teacher")
    data = s.get("/api/queries").json()
    items = data["items"] if isinstance(data, dict) else data
    assert items
    assert all(q.get("assignee") in (s.me["user"]["name"], None) for q in items)


def test_dean_scope_is_division(login, db):
    ids = set(login("dean").me["scope"]["department_ids"])
    assert dept_id(db, "CSE") in ids and dept_id(db, "MBA") not in ids


def test_security_restricted(login):
    assert login("hod_cse").get("/api/security/incidents").status_code == 403
    assert login("teacher").get("/api/security/incidents").status_code == 403
    welfare = login("welfare").get("/api/security/incidents?status=").json()
    assert welfare["domains"] == ["conduct"] and all(i["domain"] == "conduct" for i in welfare["items"])
    it = login("it").get("/api/security/incidents?status=").json()
    assert "scam" in it["domains"] and all(i["domain"] in it["domains"] for i in it["items"])


def test_incident_review_requires_notes_and_is_not_punitive(login):
    s = login("welfare")
    inc = s.get("/api/security/incidents?status=").json()["items"][0]
    # viewing is not reviewing: the principal sees flags but recording outcomes is a separate capability
    assert login("principal").post(f"/api/security/incidents/{inc['id']}/review",
                                   {"status": "confirmed", "notes": "looks real"}).status_code == 403
    assert s.post(f"/api/security/incidents/{inc['id']}/review", {"status": "confirmed", "notes": ""}).status_code == 422
    assert s.post(f"/api/security/incidents/{inc['id']}/review", {"status": "suspend_student", "notes": "x" * 5}).status_code == 422


def test_admin_endpoints_need_admin_capability(login):
    for k in ("principal", "hod_cse", "teacher"):
        assert login(k).get("/api/admin/users").status_code == 403
    assert login("it").get("/api/admin/users").status_code == 200


def test_signal_evidence_hides_unreadable_messages(login):
    s = login("hod_cse")
    sigs = s.get("/api/signals").json()
    items = sigs["items"] if isinstance(sigs, dict) else sigs
    hidden_seen = False
    for sig in items[:10]:
        d = s.get(f"/api/signals/{sig['id']}").json()
        for e in d.get("evidence", []):
            if not e["visible"]:
                hidden_seen = True
                assert "text" not in e or not e["text"]
                assert "sender" not in e or not e["sender"]
    assert hidden_seen, "expected at least one insights-only evidence item to be redacted"


def test_drilldown_respects_scope(login):
    s = login("hod_ece")
    r = s.get("/api/analytics/records?kind=issues&department=CSE")
    assert r.status_code in (200, 403, 404)
    if r.status_code == 200:
        assert r.json()["count"] == 0


@pytest.mark.parametrize("key", ["teacher", "hod_cse", "dean", "principal"])
def test_assistant_answers_within_scope(login, key, db):
    s = login(key)
    r = s.post("/api/assistant", {"question": "Which concerns are increasing in ECE?"}).json()
    scope = s.me["scope"]["department_ids"]
    if key in ("teacher", "hod_cse"):
        assert not any("ECE" in c["title"] and c["type"] == "department" for c in r["citations"])
    assert r["answer"]
    for c in r["citations"]:
        if c["type"] == "issue":
            iid = int(c["path"].rsplit("/", 1)[1])
            issue = db.get(m.Issue, iid)
            if scope is not None and issue.department_id is not None:
                assert issue.department_id in scope or key == "teacher"
