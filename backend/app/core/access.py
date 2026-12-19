"""Effective access scope.

The scope a request runs with is the INTERSECTION of:
  1. Microsoft-authorised access  - ConversationMember rows created from Graph membership (delegated) or an
                                    application-permission data source approved by a tenant administrator.
  2. Institutional role            - capabilities of the user's resolved roles.
  3. Responsibility assignments    - UserDepartmentScope / UserDivisionScope / TeachingAssignment.
  4. Application policy            - Conversation.policy (members | members_and_scope | insights_only).

Every API query is filtered through this object; the frontend merely reflects it.

Personal workspace: anyone who connects their own Microsoft Teams account may read and analyse the conversations
Microsoft lists them as a member of (PERSONAL_CAPABILITIES). A self-described position in their profile does not
change their scope; institutional scope still needs an administrator-verified role.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from sqlalchemy import select, false, true, or_, and_
from sqlalchemy.orm import Session
from . import models as m
from .capabilities import WELFARE_CATEGORIES

PERSONAL_CAPABILITIES = {"view_conversations", "use_assistant"}


@dataclass
class AccessScope:
    user: m.User
    roles: list[m.Role]
    capabilities: set[str]
    insight_scope: str  # institution | division | department | operations | self | personal
    department_ids: set[int] | None  # None == every department (institution scope)
    division_ids: set[int] = field(default_factory=set)
    member_conversation_ids: set[int] = field(default_factory=set)
    raw_conversation_ids: set[int] = field(default_factory=set)
    teaching_conversation_ids: set[int] = field(default_factory=set)
    teaching_department_ids: set[int] = field(default_factory=set)

    # ----------------------------------------------------------- helpers
    @property
    def primary_role(self) -> m.Role | None:
        return min(self.roles, key=lambda r: r.rank) if self.roles else None

    def can(self, cap: str) -> bool:
        return cap in self.capabilities

    def covers_department(self, dept_id: int | None) -> bool:
        if self.department_ids is None:
            return True
        return dept_id is not None and dept_id in self.department_ids

    def can_read_message(self, conversation_id: int) -> bool:
        return self.can("view_conversations") and conversation_id in self.raw_conversation_ids

    def dept_clause(self, column):
        if self.department_ids is None:
            return true()
        if not self.department_ids:
            return false()
        return column.in_(self.department_ids)

    # ----------------------------------------------------------- per-entity filters
    def conversation_clause(self):
        if not self.can("view_conversations") or not self.raw_conversation_ids:
            return false()
        return m.Conversation.id.in_(self.raw_conversation_ids)

    def query_clause(self):
        clauses = []
        if self.can("view_own_queries"):
            clauses.append(m.StudentQuery.assignee_user_id == self.user.id)
            if self.teaching_conversation_ids:
                clauses.append(m.StudentQuery.conversation_id.in_(self.teaching_conversation_ids))
        if self.can("view_department_queries") and self.insight_scope in ("institution", "division", "department"):
            clauses.append(self.dept_clause(m.StudentQuery.department_id))
        return or_(*clauses) if clauses else false()

    def signal_clause(self):
        clauses = []
        if self.insight_scope in ("institution", "division", "department"):
            if self.department_ids is None:
                clauses.append(true())
            elif self.department_ids:
                clauses.append(m.Signal.department_id.in_(self.department_ids))
        if self.can("view_welfare_signals"):
            clauses.append(m.Signal.category.in_(WELFARE_CATEGORIES))
        if self.teaching_conversation_ids:
            ev = (select(m.SignalEvidence.signal_id).join(m.Message, m.Message.id == m.SignalEvidence.message_id)
                  .where(m.Message.conversation_id.in_(self.teaching_conversation_ids)))
            clauses.append(and_(m.Signal.id.in_(ev), m.Signal.category.in_(
                ["academic_question", "assignment", "examination", "timetable", "communication_gap"])))
        return or_(*clauses) if clauses else false()

    def issue_clause(self):
        if not self.can("view_issues"):
            return false()
        clauses = [m.Issue.assignee_user_id == self.user.id, m.Issue.created_by == self.user.id]
        if self.insight_scope == "institution" or (self.can("view_issues") and self.department_ids is None):
            clauses.append(true())
        elif self.insight_scope in ("division", "department") and self.department_ids:
            clauses.append(m.Issue.department_id.in_(self.department_ids))
        if self.can("view_welfare_signals"):
            clauses.append(m.Issue.category.in_(WELFARE_CATEGORIES))
        return or_(*clauses)

    def incident_clause(self):
        domains = []
        if self.can("view_security_conduct"):
            domains.append("conduct")
        if self.can("view_security_scam"):
            domains.append("scam")
        if not domains:
            return false()
        # Security roles are institution-level by default; a department-scoped role that is granted a security
        # capability by an administrator only sees incidents in its departments.
        dept = (self.dept_clause(m.SecurityIncident.department_id)
                if self.insight_scope in ("division", "department") else true())
        return and_(m.SecurityIncident.domain.in_(domains), dept)

    def summary(self) -> dict:
        return {
            "insight_scope": self.insight_scope,
            "department_ids": None if self.department_ids is None else sorted(self.department_ids),
            "division_ids": sorted(self.division_ids),
            "conversations_readable": len(self.raw_conversation_ids),
            "conversations_member": len(self.member_conversation_ids),
            "teaching_conversations": sorted(self.teaching_conversation_ids),
            "capabilities": sorted(self.capabilities),
        }


_SCOPE_ORDER = {"institution": 0, "division": 1, "department": 2, "self": 3}


def build_scope(db: Session, user: m.User) -> AccessScope:
    roles = [ur.role for ur in user.roles]
    caps: set[str] = set()
    for r in roles:
        caps.update(r.capabilities or [])
    from ..services.personal import has_personal_source
    personal = has_personal_source(db, user.id)
    if personal:
        caps |= PERSONAL_CAPABILITIES

    # ---- 3. responsibility assignments -> departments in scope
    insight_roles = [r for r in roles if any(c in (r.capabilities or []) for c in
                                             ("view_institution_insights", "view_division_insights",
                                              "view_department_insights"))]
    division_ids = {s.division_id for s in user.division_scopes}
    dept_ids: set[int] | None = set()
    scope_level = "self" if roles else "personal"
    for r in sorted(roles, key=lambda r: _SCOPE_ORDER.get(r.scope_level, 9)):
        if r.scope_level == "institution" and ("view_institution_insights" in r.capabilities
                                               or "view_issues" in r.capabilities
                                               or "view_welfare_signals" in r.capabilities):
            if "view_institution_insights" in r.capabilities:
                dept_ids, scope_level = None, "institution"
                break
    if dept_ids is not None:
        for r in insight_roles:
            if r.scope_level == "division" and "view_division_insights" in r.capabilities and division_ids:
                ids = db.scalars(select(m.Department.id).where(m.Department.division_id.in_(division_ids))).all()
                dept_ids.update(ids)
                scope_level = "division" if scope_level in ("self", "none", "department") else scope_level
            if r.scope_level == "department" and "view_department_insights" in r.capabilities:
                dept_ids.update(s.department_id for s in user.department_scopes
                                if s.relation in ("head", "coordinator"))
                if scope_level in ("self", "none"):
                    scope_level = "department"
    # Institution-scoped operational roles (admin officer) see all departments' issues but no insights.
    issue_all = any(r.scope_level == "institution" and "assign_issues" in r.capabilities for r in roles)
    if dept_ids is not None and issue_all and scope_level in ("self", "none"):
        scope_level = "operations"

    teaching = user.teaching
    teaching_conv = {t.conversation_id for t in teaching if t.conversation_id}
    teaching_depts = {t.department_id for t in teaching}

    # ---- 1. Microsoft-authorised access
    member_ids = set(db.scalars(select(m.ConversationMember.conversation_id)
                                .where(m.ConversationMember.user_id == user.id)).all())

    # ---- 4. application policy
    raw: set[int] = set()
    if "view_conversations" in caps:
        rows = db.execute(select(m.Conversation.id, m.Conversation.policy, m.Conversation.department_id,
                                 m.Conversation.membership_type, m.DataSource.mode)
                          .outerjoin(m.DataSource, m.DataSource.id == m.Conversation.data_source_id)).all()
        for cid, policy, dept, membership, mode in rows:
            if policy == "insights_only":
                continue
            if cid in member_ids:
                raw.add(cid)
            elif (policy == "members_and_scope" and membership == "standard" and mode == "application"
                  and scope_level in ("institution", "division", "department")
                  and (dept_ids is None or dept in dept_ids)):
                # Institutionally authorised (tenant-admin-consented application access) standard channel
                # in a department the user is responsible for.
                raw.add(cid)

    return AccessScope(user=user, roles=roles, capabilities=caps, insight_scope=scope_level,
                       department_ids=None if scope_level == "operations" else dept_ids,
                       division_ids=division_ids, member_conversation_ids=member_ids, raw_conversation_ids=raw,
                       teaching_conversation_ids=teaching_conv, teaching_department_ids=teaching_depts)
