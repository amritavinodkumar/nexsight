from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from datetime import timedelta
from ..core.security import get_ctx, require, Ctx
from ..core import models as m
from ..core.audit import audit
from ..services import intel, reports
from ..ai import assistant
from ..ai.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/api", tags=["insights"])


# ====================================================================== analytics
@router.get("/analytics")
def analytics(days: int = Query(30, ge=7, le=180), department: str | None = None, category: str | None = None,
              ctx: Ctx = Depends(get_ctx)):
    s, db = ctx.scope, ctx.db
    personal = s.insight_scope not in ("institution", "division", "department")
    if personal and not s.teaching_conversation_ids:
        raise HTTPException(403, "Analytics are not part of your role")
    cats = intel.category_distribution(db, s, days, department)
    if category:
        cats = [c for c in cats if c["category"] == category]
    matrix = [] if personal else intel.concern_matrix(db, s, days, category)
    if department:
        matrix = [r for r in matrix if r["department"] == department]
    act = intel.weekly_activity(db, s, weeks=max(4, min(26, days // 7)), department=department)
    flow = intel.issue_flow(db, s, weeks=max(4, min(26, days // 7)))
    q = intel.query_summary(db, s, days, mine_only=personal)
    deps = [] if personal else intel.department_overview(db, s, days)
    return {"personal": personal, "days": days, "filters": {"department": department, "category": category},
            "categories": cats, "matrix": matrix, "activity": act, "issue_flow": flow, "queries": q,
            "departments": deps, "available_departments": sorted({d["code"] for d in deps}),
            "available_categories": [{"key": k, "label": CATEGORY_LABELS[k]} for k in intel.CONCERN_CATS],
            "summary": _narrate(cats, matrix, act, q, deps, days)}


def _narrate(cats, matrix, act, q, deps, days) -> list[str]:
    out = []
    total = sum(c["value"] for c in cats)
    if total:
        top = cats[0]
        out.append(f"{total} student concern messages in the last {days} days; the largest category is "
                   f"{top['label'].lower()} ({top['value']}, {round(top['value'] / total * 100)}%).")
    if matrix:
        d = matrix[0]
        out.append(f"{d['department']} has the most concern messages ({d['total']}).")
    if len(act) >= 4:
        recent = sum(w["concerns"] for w in act[-2:])
        prev = sum(w["concerns"] for w in act[-4:-2])
        if prev:
            ch = round((recent - prev) / prev * 100)
            out.append(f"Concerns over the last two weeks are {'up' if ch > 0 else 'down'} {abs(ch)}% on the two weeks before."
                       if ch else "Concern volume is flat compared with the previous two weeks.")
    if q["median_response_h"] is not None:
        out.append(f"Median time to a first staff response is {q['median_response_h']} hours; "
                   f"{q['pending'] + q['follow_up']} queries remain open.")
    rising = [d for d in deps if (d["concern_change"] or 0) >= 30 and d["concerns"] >= 5]
    if rising:
        out.append("Notable increases: " + ", ".join(f"{d['code']} +{d['concern_change']}%" for d in rising) + ".")
    return out or ["Not enough data in this period to summarise."]


@router.get("/analytics/records")
def analytics_records(kind: str = Query(pattern="^(concerns|queries|issues)$"), days: int = 30,
                      department: str | None = None, category: str | None = None, week_end: str | None = None,
                      status: str | None = None, ctx: Ctx = Depends(get_ctx)):
    """Drill-down: the underlying records behind a chart element, filtered by the same scope."""
    s, db = ctx.scope, ctx.db
    depts = intel.dept_map(db)
    if kind == "concerns":
        stmt = (select(m.Message).join(m.MessageInsight).join(m.Conversation)
                .where(intel.analytic_conv_clause(s), m.MessageInsight.category.in_(intel.CONCERN_CATS),
                       m.Message.sender_type == "student", m.Message.created_at >= intel.since(days))
                .options(selectinload(m.Message.conversation), selectinload(m.Message.insight))
                .order_by(m.Message.created_at.desc()).limit(300))
        if department:
            stmt = stmt.join(m.Department, m.Department.id == m.Conversation.department_id).where(m.Department.code == department)
        if category:
            stmt = stmt.where(m.MessageInsight.category == category)
        rows = db.scalars(stmt).all()
        if week_end:
            rows = [r for r in rows if _in_week(r.created_at, week_end)]
        items = [{**intel.message_ref(s, r, depts), "category": r.insight.category,
                  "category_label": CATEGORY_LABELS[r.insight.category], "department": depts.get(r.conversation.department_id)}
                 for r in rows]
        return {"kind": kind, "count": len(items), "visible": sum(1 for i in items if i["visible"]), "items": items}
    if kind == "queries":
        rows = intel.queries(db, s, status=[status] if status else None, days=days, department=department,
                             mine_only=s.insight_scope not in ("institution", "division", "department"))
        if week_end:
            rows = [r for r in rows if _in_week(r.asked_at, week_end)]
        return {"kind": kind, "count": len(rows), "items": [intel.query_row(s, q, depts) for q in rows]}
    rows = intel.issues(db, s, status=[status] if status else None, department=department, category=category)
    return {"kind": kind, "count": len(rows), "items": [intel.issue_row(i, depts) for i in rows]}


def _in_week(t, week_end: str) -> bool:
    now = m.utcnow()
    for w in range(0, 30):
        end = now - timedelta(days=7 * w)
        if end.strftime("%d %b") == week_end:
            return end - timedelta(days=7) <= t < end
    return False


# ====================================================================== assistant
class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


@router.post("/assistant")
def ask(body: Ask, ctx: Ctx = Depends(require("use_assistant"))):
    out = assistant.answer(ctx.db, ctx.scope, body.question)
    # audit metadata only (no answer text) to keep the audit log free of sensitive content
    audit(ctx.db, ctx.user.id, "assistant.query", "assistant", None, ctx.ip, intent=out["intent"],
          citations=len(out["citations"]), engine=out.get("engine"))
    ctx.db.commit()
    return out


@router.get("/assistant/suggestions")
def suggestions(ctx: Ctx = Depends(require("use_assistant"))):
    s = ctx.scope
    return assistant.SUGGESTIONS.get(s.insight_scope if s.insight_scope in assistant.SUGGESTIONS else "self")


# ====================================================================== reports
@router.get("/reports")
def report_kinds(ctx: Ctx = Depends(require("generate_reports"))):
    return {"kinds": reports.available(ctx.scope), "can_export": ctx.scope.can("export_data"),
            "departments": sorted(ctx.scope.department_ids and [intel.dept_map(ctx.db)[d] for d in ctx.scope.department_ids]
                                  or ([] if ctx.scope.department_ids is not None else list(intel.dept_map(ctx.db).values())))}


@router.get("/reports/{kind}")
def report(kind: str, days: int | None = Query(None, ge=1, le=365), department: str | None = None,
           format: str = Query("json", pattern="^(json|pdf|csv)$"), ctx: Ctx = Depends(require("generate_reports"))):
    try:
        rep = reports.build(ctx.db, ctx.scope, kind, days, department)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    if format == "json":
        return rep
    if not ctx.scope.can("export_data"):
        raise HTTPException(403, "Requires capability: export_data")
    audit(ctx.db, ctx.user.id, "report.export", "report", kind, ctx.ip, format=format, days=rep["days"],
          department=department, scope=rep["scope"])
    ctx.db.commit()
    fname = f"nexsight-{kind}-{m.utcnow():%Y%m%d}"
    if format == "csv":
        return Response(reports.to_csv(rep), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{fname}.csv"'})
    return Response(reports.to_pdf(rep), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})
