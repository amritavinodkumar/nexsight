"""Report generation (scoped) with PDF (ReportLab) and CSV output."""
from __future__ import annotations
import csv, io, re
from datetime import timedelta
from xml.sax.saxutils import escape
from sqlalchemy.orm import Session
from ..core import models as m
from ..core.access import AccessScope
from . import intel
from ..ai.classifier import CATEGORY_LABELS

KINDS = {
    "daily": ("Daily summary", 1, None),
    "weekly_department": ("Weekly departmental report", 7, "insight"),
    "monthly_institution": ("Monthly institutional report", 30, "broad"),
    "unresolved_issues": ("Unresolved issue report", 90, "issues"),
    "student_queries": ("Student query report", 30, "queries"),
    "emerging_concerns": ("Emerging concern report", 30, "signals"),
    "security": ("Security & conduct report (restricted)", 30, "security"),
}


def available(scope: AccessScope) -> list[dict]:
    out = []
    for k, (title, days, req) in KINDS.items():
        ok = scope.can("generate_reports") and (
            req is None or (req == "insight" and scope.insight_scope in ("institution", "division", "department"))
            or (req == "broad" and scope.insight_scope in ("institution", "division"))
            or (req == "issues" and scope.can("view_issues"))
            or (req == "queries" and (scope.can("view_own_queries") or scope.can("view_department_queries")))
            or (req == "signals" and (scope.insight_scope in ("institution", "division", "department")
                                      or scope.can("view_welfare_signals")))
            or (req == "security" and (scope.can("view_security_conduct") or scope.can("view_security_scam"))))
        if ok:
            out.append({"kind": k, "title": title, "default_days": days})
    return out


def _table(columns, rows):
    return {"columns": columns, "rows": rows}


def build(db: Session, scope: AccessScope, kind: str, days: int | None = None, department: str | None = None) -> dict:
    if kind not in {a["kind"] for a in available(scope)}:
        raise PermissionError("This report is not available for your role")
    title, default_days, _ = KINDS[kind]
    days = days or default_days
    depts = intel.dept_map(db)
    mine = scope.insight_scope not in ("institution", "division", "department")
    sections = []
    demo = db.query(m.Message.id).filter(m.Message.is_demo.is_(True)).first() is not None

    def sec(heading, paragraphs=(), table=None):
        sections.append({"heading": heading, "paragraphs": list(paragraphs), "table": table})

    if kind in ("daily", "weekly_department", "monthly_institution"):
        if not mine:
            ov = [d for d in intel.department_overview(db, scope, days) if not department or d["code"] == department]
            sec("Department overview", [f"Figures cover the last {days} day(s)."],
                _table(["Department", "Messages", "Student concerns", "Change vs prior", "Pending queries",
                        "Open issues", "Signals"],
                       [[d["code"], d["messages"], d["concerns"],
                         f"{d['concern_change']}%" if d["concern_change"] is not None else "—", d["pending_queries"],
                         d["open_issues"], d["signals"]] for d in ov]))
            cats = intel.category_distribution(db, scope, days, department)
            sec("Concern categories", table=_table(["Category", "Messages"], [[c["label"], c["value"]] for c in cats]))
        q = intel.query_summary(db, scope, days=max(days, 7), mine_only=mine)
        sec("Student queries", [intel.daily_summary_sentence(q, mine=mine)],
            _table(["Subject", "Pending / follow-up"], [[x["name"], x["value"]] for x in q["by_subject"]]))
        sigs = [s for s in intel.signals(db, scope, state=["detected", "under_review", "verified"])
                if s.last_seen >= m.utcnow() - timedelta(days=max(days, 7))]
        sec("Recurring concerns (Silent Signals)", ["Detected patterns unless marked verified."],
            _table(["Signal", "Department", "Occurrences", "Trend", "Confidence", "State"],
                   [[s.title, depts.get(s.department_id, "—"), s.occurrences, s.trend, f"{s.confidence:.0%}", s.state]
                    for s in sigs]))
        iss = intel.issues(db, scope, status=intel.OPEN_ISSUE, assigned_to_me=mine)
        sec("Open issues", table=_table(["Ref", "Title", "Department", "Priority", "Status", "Assignee"],
                                        [[i.ref, i.title, depts.get(i.department_id, "—"), i.priority, i.status,
                                          i.assignee.display_name if i.assignee else "—"] for i in iss]))
    elif kind == "unresolved_issues":
        iss = intel.issues(db, scope, status=intel.OPEN_ISSUE, department=department)
        now = m.utcnow()
        sec("Unresolved issues", [f"{len(iss)} unresolved issues; {sum(1 for i in iss if i.due_at and i.due_at < now)} past due."],
            _table(["Ref", "Title", "Category", "Department", "Priority", "Status", "Age (days)", "Assignee", "Escalation"],
                   [[i.ref, i.title, CATEGORY_LABELS.get(i.category, i.category), depts.get(i.department_id, "—"),
                     i.priority, i.status, (now - i.created_at).days, i.assignee.display_name if i.assignee else "—",
                     i.escalation_level] for i in iss]))
    elif kind == "student_queries":
        qs = intel.queries(db, scope, days=days, mine_only=mine, department=department)
        summ = intel.query_summary(db, scope, days, mine_only=mine)
        sec("Summary", [intel.daily_summary_sentence(summ, mine=mine),
                        f"Median time to first staff response: {summ['median_response_h']} h." if summ["median_response_h"]
                        else "No staff responses recorded in this period.",
                        "Response times are descriptive only and depend on timetables, leave and channel choice."])
        sec("Queries", table=_table(["Asked", "Subject", "Category", "Status", "AI answer state", "Assignee", "Question"],
                                    [[q.asked_at.strftime("%Y-%m-%d"), q.subject or "—",
                                      CATEGORY_LABELS.get(q.category, q.category), q.status, q.ai_state,
                                      q.assignee.display_name if q.assignee else "—",
                                      q.question_text if scope.can_read_message(q.conversation_id) else "[restricted]"]
                                     for q in qs]))
    elif kind == "emerging_concerns":
        sigs = intel.signals(db, scope, department=department)
        em = [s for s in sigs if s.trend in ("rising", "new")]
        sec("Emerging concerns", [f"{len(em)} of {len(sigs)} recurring concerns are rising or new."],
            _table(["Signal", "Category", "Department", "Occurrences", "People", "First seen", "Latest", "Confidence",
                    "Impact", "Trend", "State", "Suggested action"],
                   [[s.title, CATEGORY_LABELS.get(s.category), depts.get(s.department_id, "—"), s.occurrences,
                     s.distinct_senders, s.first_seen.strftime("%Y-%m-%d"), s.last_seen.strftime("%Y-%m-%d"),
                     f"{s.confidence:.0%}", s.impact, s.trend, s.state, s.suggested_action] for s in sigs]))
    elif kind == "security":
        inc = intel.incidents(db, scope)
        sec("Potential incidents", ["Flags are for human verification only. They are not findings of misconduct and "
                                    "must not be used for automatic disciplinary decisions."],
            _table(["#", "Domain", "Type", "Severity", "Confidence", "Department", "Status", "Detected"],
                   [[x.id, x.domain, x.kind, x.severity, f"{x.confidence:.0%}", depts.get(x.department_id, "—"),
                     x.status, x.created_at.strftime("%Y-%m-%d")] for x in inc]))
    scope_label = ("Institution-wide" if scope.insight_scope == "institution" else
                   ", ".join(sorted(depts[d] for d in scope.department_ids)) if scope.department_ids else
                   "Personal scope")
    return {"kind": kind, "title": title, "days": days, "generated_at": m.utcnow().isoformat(),
            "generated_for": scope.user.display_name, "scope": scope_label, "department": department,
            "data_label": "DEMONSTRATION DATA — synthetic records" if demo else "Live synchronised data",
            "sections": sections}


def to_csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([report["title"], report["scope"], report["generated_at"], report["data_label"]])
    for s in report["sections"]:
        if s["table"]:
            w.writerow([])
            w.writerow(["# " + s["heading"]])
            w.writerow(s["table"]["columns"])
            for r in s["table"]["rows"]:
                w.writerow([_csv_safe(x) for x in r])
    return buf.getvalue()


def _csv_safe(v):
    """Neutralise spreadsheet formula injection from message text."""
    if isinstance(v, (int, float)):
        return v
    s = str(v)
    if re.fullmatch(r"[+-]?\d+(\.\d+)?%?", s):
        return s  # plain numbers / percentages are safe
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def to_pdf(report: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title=report["title"])
    ss = getSampleStyleSheet()
    navy = colors.HexColor("#141B34")
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=18, textColor=navy, alignment=0, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, textColor=navy, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    cell = ParagraphStyle("c", parent=body, fontSize=7.5, leading=9.5)
    meta = ParagraphStyle("m", parent=body, textColor=colors.HexColor("#5B6385"))
    story = [Paragraph("NexSight · " + escape(report["title"]), h1),
             Paragraph(escape(f"Scope: {report['scope']} · Period: last {report['days']} day(s) · Generated "
                              f"{report['generated_at'][:16].replace('T', ' ')} UTC for {report['generated_for']}"), meta),
             Paragraph("<b>" + escape(report["data_label"]) + "</b>", meta), Spacer(1, 6)]
    for s in report["sections"]:
        story.append(Paragraph(escape(s["heading"]), h2))
        for p in s["paragraphs"]:
            story.append(Paragraph(escape(p), body))
        t = s["table"]
        if t and t["rows"]:
            data = [[Paragraph("<b>" + escape(str(c)) + "</b>", cell) for c in t["columns"]]] + \
                   [[Paragraph(escape(str(v))[:600], cell) for v in r] for r in t["rows"][:400]]
            tbl = Table(data, repeatRows=1, hAlign="LEFT")
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6E8F5")),
                                     ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9CDE3")),
                                     ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F8FC")])]))
            story.append(tbl)
        elif t:
            story.append(Paragraph("No records.", meta))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Generated by NexSight from records the requesting user is authorised to access. "
                           "Detected patterns are not verified incidents.", meta))
    doc.build(story)
    return buf.getvalue()
