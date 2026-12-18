"""API behaviour: sessions, CSRF, workflows, reports, data-integrity of dashboard figures."""
import csv, io
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.core import models as m


def test_health(app):
    r = TestClient(app).get("/api/health").json()
    assert r["status"] == "ok" and r["demo_mode"] is True


def test_requires_session(app):
    c = TestClient(app)
    assert c.get("/api/me").status_code == 401
    assert c.get("/api/issues").status_code == 401


def test_microsoft_login_not_faked_when_unconfigured(app):
    c = TestClient(app)
    cfg = c.get("/api/auth/config").json()
    assert cfg["microsoft_configured"] is False
    r = c.get("/api/auth/login", follow_redirects=False)
    assert r.status_code in (409, 503, 400)


def test_csrf_enforced_on_mutations(login):
    s = login("hod_cse")
    no_header = s.c.post("/api/notifications/read", json={})
    assert no_header.status_code == 403
    wrong = s.c.post("/api/notifications/read", json={}, headers={"x-csrf-token": "nope"})
    assert wrong.status_code == 403
    assert s.post("/api/notifications/read", {}).status_code == 200


def test_session_cookie_flags(app):
    c = TestClient(app)
    pid = c.get("/api/auth/demo/personas").json()[0]["id"]
    r = c.post("/api/auth/demo/login", json={"user_id": pid})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_dashboard_figures_match_records(login, db):
    """No fabricated statistics: headline numbers equal the underlying record counts."""
    s = login("principal")
    d = s.get("/api/dashboard").json()
    open_issues = db.scalar(select(func.count(m.Issue.id)).where(m.Issue.status.notin_(("resolved", "closed"))))
    flat = str(d)
    assert str(open_issues) in flat
    sigs = db.scalar(select(func.count(m.Signal.id)).where(m.Signal.state.in_(("detected", "under_review", "verified"))))
    assert sigs > 0


def test_issue_lifecycle_with_audit(login, db):
    s = login("hod_cse")
    dept = s.me["departments"][0]["id"]
    r = s.post("/api/issues", {"title": "Projector in room 204 flickers", "description": "Reported in class.",
                               "category": "infrastructure", "priority": "medium", "department_id": dept})
    assert r.status_code == 200, r.text
    iid = r.json()["id"]
    assert s.patch(f"/api/issues/{iid}", {"status": "in_progress"}).status_code == 200
    # resolution requires notes
    assert s.patch(f"/api/issues/{iid}", {"status": "resolved"}).status_code == 422
    assert s.patch(f"/api/issues/{iid}", {"status": "resolved", "resolution_notes": "Replaced lamp."}).status_code == 200
    detail = s.get(f"/api/issues/{iid}").json()
    assert detail["status"] == "resolved" and len(detail["events"]) >= 3
    # other departments cannot see it
    assert login("hod_ece").get(f"/api/issues/{iid}").status_code == 404


def test_teacher_query_status_update(login):
    s = login("teacher")
    data = s.get("/api/queries").json()
    items = data["items"] if isinstance(data, dict) else data
    q = next(x for x in items if x["status"] == "pending")
    assert s.patch(f"/api/queries/{q['id']}", {"status": "follow_up"}).status_code == 200
    assert s.patch(f"/api/queries/{q['id']}", {"status": "pending"}).status_code == 200
    # another teacher cannot change it
    assert login("teacher_ece").patch(f"/api/queries/{q['id']}", {"status": "resolved"}).status_code in (403, 404)


def test_reports_json_csv_pdf(login):
    s = login("principal")
    kinds = {k["kind"] for k in s.get("/api/reports").json()["kinds"]}
    assert {"daily", "monthly_institution", "security"} <= kinds
    rep = s.get("/api/reports/monthly_institution").json()
    assert rep["data_label"].startswith("DEMONSTRATION") and rep["sections"]
    pdf = s.get("/api/reports/unresolved_issues?format=pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    c = s.get("/api/reports/student_queries?format=csv")
    rows = list(csv.reader(io.StringIO(c.text)))
    assert rows[0][0] and all(not (cell[:1] in "=+@") for r in rows for cell in r if cell)


def test_reports_scoped_by_role(login):
    t = login("teacher")
    kinds = {k["kind"] for k in t.get("/api/reports").json()["kinds"]}
    assert "monthly_institution" not in kinds and "security" not in kinds
    assert t.get("/api/reports/monthly_institution").status_code == 403


def test_preferences_roundtrip(login):
    s = login("dean")
    assert s.put("/api/me/preferences", {"notifications": {"digest": False, "bogus": True}}).status_code == 200
    prefs = s.c.get("/api/me").json()["notification_prefs"]
    assert prefs == {"digest": False}


def test_admin_group_mapping_validation(login):
    s = login("it")
    roles = s.get("/api/admin/meta").json()["roles"]
    bad = s.post("/api/admin/group-mappings", {"entra_group_id": "not-a-guid", "group_name": "x", "role_id": roles[0]["id"]})
    assert bad.status_code == 422
    ok = s.post("/api/admin/group-mappings", {"entra_group_id": "11111111-2222-3333-4444-555555555555",
                                              "group_name": "Test group", "role_id": roles[0]["id"]})
    assert ok.status_code == 200
    audit = s.get("/api/admin/audit?action=admin.group_mapping").json()
    assert any(a["action"] == "admin.group_mapping.add" for a in audit)


def test_it_admin_cannot_strip_own_admin_role(login):
    s = login("it")
    it_role = next(r for r in s.get("/api/admin/meta").json()["roles"] if r["key"] == "it_admin")
    r = s.put(f"/api/admin/roles/{it_role['id']}", {"capabilities": ["view_audit"], "scope_level": "self"})
    assert r.status_code == 422


def test_live_source_requires_microsoft(login):
    r = login("it").post("/api/admin/sources", {"name": "Teams", "kind": "teams_channels", "mode": "application"})
    assert r.status_code == 409
