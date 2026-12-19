"""NexSight data model.

Access-relevant relationships:
  * Role / UserRole            -> institutional role (resolved from Entra app roles, group mappings, admin mappings)
  * UserDepartmentScope        -> department responsibilities (HOD of, member of, coordinator of)
  * UserDivisionScope          -> division responsibilities (Dean)
  * ConversationMember         -> Microsoft-authorized access to a conversation (from Graph membership)
  * Conversation.policy        -> application policy for raw message visibility
"""
from datetime import datetime, timezone
from sqlalchemy import (Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Index)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base, EmbeddingVector
from .config import get_settings

DIM = get_settings().embedding_dim


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ts(nullable: bool = False, default=True):
    return mapped_column(DateTime(timezone=True), nullable=nullable, default=utcnow if default else None)


# ---------------------------------------------------------------- organisation
class Division(Base):
    __tablename__ = "divisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    division_id: Mapped[int | None] = mapped_column(ForeignKey("divisions.id"))
    division: Mapped[Division | None] = relationship()


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    # institution | division | department | self
    scope_level: Mapped[str] = mapped_column(String(32), default="self")
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    # Value of the Entra ID app role (appRoles[].value in the app manifest) that maps to this role
    entra_app_role: Mapped[str | None] = mapped_column(String(120), unique=True)
    # Lower = more senior; used to choose the primary experience when a user holds several roles
    rank: Mapped[int] = mapped_column(Integer, default=100)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    entra_oid: Mapped[str | None] = mapped_column(String(64), unique=True)
    tenant_id: Mapped[str | None] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(200))
    # staff | student | unknown  (students are message authors; they do not sign in)
    user_type: Mapped[str] = mapped_column(String(16), default="staff")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # Administrator verification of the resolved role/department mapping
    mapping_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = ts()
    last_login_at: Mapped[datetime | None] = ts(True, False)
    entra_groups: Mapped[list] = mapped_column(JSON, default=list)
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)

    roles: Mapped[list["UserRole"]] = relationship(back_populates="user", cascade="all, delete-orphan",
                                                  foreign_keys="UserRole.user_id")
    department_scopes: Mapped[list["UserDepartmentScope"]] = relationship(cascade="all, delete-orphan")
    division_scopes: Mapped[list["UserDivisionScope"]] = relationship(cascade="all, delete-orphan")
    teaching: Mapped[list["TeachingAssignment"]] = relationship(cascade="all, delete-orphan")


class UserProfile(Base):
    """What the person told NexSight about their work. Used ONLY as context for analysis and the assistant:
    a self-described position never grants access (access comes from Microsoft + administrator-verified roles)."""
    __tablename__ = "user_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    preferred_name: Mapped[str | None] = mapped_column(String(80))
    institution_name: Mapped[str | None] = mapped_column(String(200))
    institution_type: Mapped[str | None] = mapped_column(String(32))
    position: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(160))
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)  # keys from PROFILE_RESPONSIBILITIES
    audiences: Mapped[list] = mapped_column(JSON, default=list)  # who usually messages them
    subjects: Mapped[list] = mapped_column(JSON, default=list)  # [{"subject": "DBMS", "class": "CSE 3rd year"}]
    notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = ts(True, False)
    updated_at: Mapped[datetime] = ts()


class PersonalItemState(Base):
    """A person's own decision on a message NexSight thinks may need their reply (never shared, never inferred)."""
    __tablename__ = "personal_item_states"
    __table_args__ = (UniqueConstraint("user_id", "message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(16))  # handled | not_for_me
    at: Mapped[datetime] = ts()


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    # entra_app_role | entra_group | admin | demo
    source: Mapped[str] = mapped_column(String(32))
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = ts()
    user: Mapped[User] = relationship(back_populates="roles", foreign_keys=[user_id])
    role: Mapped[Role] = relationship()


class UserDepartmentScope(Base):
    __tablename__ = "user_department_scopes"
    __table_args__ = (UniqueConstraint("user_id", "department_id", "relation"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    relation: Mapped[str] = mapped_column(String(32))  # head | member | coordinator | welfare
    source: Mapped[str] = mapped_column(String(32), default="admin")
    department: Mapped[Department] = relationship()


class UserDivisionScope(Base):
    __tablename__ = "user_division_scopes"
    __table_args__ = (UniqueConstraint("user_id", "division_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    division_id: Mapped[int] = mapped_column(ForeignKey("divisions.id"))
    source: Mapped[str] = mapped_column(String(32), default="admin")
    division: Mapped[Division] = relationship()


class TeachingAssignment(Base):
    __tablename__ = "teaching_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"))
    subject: Mapped[str] = mapped_column(String(120))
    class_label: Mapped[str] = mapped_column(String(120))


class GroupRoleMapping(Base):
    """Administrator-managed mapping: Entra security group -> NexSight role (+ optional department/division)."""
    __tablename__ = "group_role_mappings"
    id: Mapped[int] = mapped_column(primary_key=True)
    entra_group_id: Mapped[str] = mapped_column(String(64), index=True)
    group_name: Mapped[str] = mapped_column(String(200))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    division_id: Mapped[int | None] = mapped_column(ForeignKey("divisions.id"))
    relation: Mapped[str] = mapped_column(String(32), default="member")
    role: Mapped[Role] = relationship()
    department: Mapped[Department | None] = relationship()
    division: Mapped[Division | None] = relationship()


# ---------------------------------------------------------------- data sources
class DataSource(Base):
    __tablename__ = "data_sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # teams_channels | chats | meeting_transcripts
    kind: Mapped[str] = mapped_column(String(32))
    # delegated | application | demo
    mode: Mapped[str] = mapped_column(String(16))
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. {"team_ids": [...], "department_map": {...}}
    status: Mapped[str] = mapped_column(String(32), default="idle")  # idle | running | error | needs_consent
    status_detail: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = ts(True, False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = ts()


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    graph_id: Mapped[str] = mapped_column(String(128), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    data_source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    department: Mapped[Department | None] = relationship()


class Conversation(Base):
    """A Teams channel, group chat, 1:1 chat or meeting transcript."""
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    graph_id: Mapped[str] = mapped_column(String(255), unique=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    data_source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id"))
    name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(16))  # channel | group_chat | one_on_one | meeting
    # audience classification helps the AI: student_class | faculty | leadership | mixed
    audience: Mapped[str] = mapped_column(String(32), default="mixed")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    class_label: Mapped[str | None] = mapped_column(String(120))
    subject: Mapped[str | None] = mapped_column(String(120))
    membership_type: Mapped[str] = mapped_column(String(16), default="standard")  # standard | private | shared
    # Application policy for raw message visibility:
    #   members           - raw messages visible to authorised members only
    #   members_and_scope - also visible to users whose role scope covers the department (only if they are members
    #                       or the source was connected with application-level institutional authorisation)
    #   insights_only     - nobody sees raw text in NexSight; only derived insights
    policy: Mapped[str] = mapped_column(String(32), default="members")
    web_url: Mapped[str | None] = mapped_column(Text)
    delta_link: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = ts(True, False)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    team: Mapped[Team | None] = relationship()
    department: Mapped[Department | None] = relationship()


class ConversationMember(Base):
    __tablename__ = "conversation_members"
    __table_args__ = (UniqueConstraint("conversation_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner | member
    source: Mapped[str] = mapped_column(String(16), default="graph")  # graph | demo


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    graph_id: Mapped[str] = mapped_column(String(255), unique=True)  # duplicate prevention
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"), index=True)  # thread root
    sender_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    sender_name: Mapped[str] = mapped_column(String(200))
    sender_type: Mapped[str] = mapped_column(String(16), default="unknown")  # student | faculty | staff | unknown
    body_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    edited_at: Mapped[datetime | None] = ts(True, False)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    redacted: Mapped[bool] = mapped_column(Boolean, default=False)  # body purged by retention policy
    web_url: Mapped[str | None] = mapped_column(Text)
    mentions: Mapped[list] = mapped_column(JSON, default=list)  # user ids mentioned
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    processed_at: Mapped[datetime | None] = ts(True, False)
    embedding = mapped_column(EmbeddingVector(DIM), nullable=True)
    conversation: Mapped[Conversation] = relationship()
    sender: Mapped[User | None] = relationship()
    insight: Mapped["MessageInsight | None"] = relationship(back_populates="message", uselist=False,
                                                           cascade="all, delete-orphan")


class MessageInsight(Base):
    __tablename__ = "message_insights"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(48), index=True)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    topic: Mapped[str] = mapped_column(String(200), default="")
    subject: Mapped[str | None] = mapped_column(String(120))
    is_question: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_response: Mapped[bool] = mapped_column(Boolean, default=False)
    # not_question | conversational | unanswered | answered | partially_answered | needs_clarification
    answer_state: Mapped[str] = mapped_column(String(32), default="not_question")
    urgency: Mapped[float] = mapped_column(Float, default=0.0)
    sentiment: Mapped[float] = mapped_column(Float, default=0.0)
    escalate: Mapped[bool] = mapped_column(Boolean, default=False)
    suggested_handler: Mapped[str | None] = mapped_column(String(64))
    harassment_score: Mapped[float] = mapped_column(Float, default=0.0)
    scam_score: Mapped[float] = mapped_column(Float, default=0.0)
    injection_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[dict] = mapped_column(JSON, default=dict)
    engine: Mapped[str] = mapped_column(String(32), default="local-v1")
    message: Mapped[Message] = relationship(back_populates="insight")


# ---------------------------------------------------------------- intelligence records
class StudentQuery(Base):
    __tablename__ = "student_queries"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), unique=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    assignee_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(48))
    question_text: Mapped[str] = mapped_column(Text)
    ai_state: Mapped[str] = mapped_column(String(32))  # from MessageInsight.answer_state
    # pending | answered | follow_up | resolved   (teacher-controlled; initialised from ai_state)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    status_set_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status_set_at: Mapped[datetime | None] = ts(True, False)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    first_response_at: Mapped[datetime | None] = ts(True, False)
    faq_key: Mapped[str | None] = mapped_column(String(64), index=True)
    message: Mapped[Message] = relationship()
    conversation: Mapped[Conversation] = relationship()
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_user_id])


class Signal(Base):
    """Silent Signal: a *detected pattern* across conversations. Not a verified incident until a human verifies it."""
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)  # stable cluster key
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(48), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    department_ids: Mapped[list] = mapped_column(JSON, default=list)
    occurrences: Mapped[int] = mapped_column(Integer)
    distinct_conversations: Mapped[int] = mapped_column(Integer)
    distinct_senders: Mapped[int] = mapped_column(Integer)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float] = mapped_column(Float)
    impact: Mapped[str] = mapped_column(String(16))  # low | medium | high
    trend: Mapped[str] = mapped_column(String(16))  # rising | steady | falling | new
    weekly_counts: Mapped[list] = mapped_column(JSON, default=list)
    suggested_action: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    # detected | under_review | verified | dismissed | promoted
    state: Mapped[str] = mapped_column(String(16), default="detected", index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    review_note: Mapped[str | None] = mapped_column(Text)
    issue_id: Mapped[int | None] = mapped_column(ForeignKey("issues.id"))
    centroid = mapped_column(EmbeddingVector(DIM), nullable=True)
    created_at: Mapped[datetime] = ts()
    updated_at: Mapped[datetime] = ts()
    department: Mapped[Department | None] = relationship()
    evidence: Mapped[list["SignalEvidence"]] = relationship(cascade="all, delete-orphan")


class SignalEvidence(Base):
    __tablename__ = "signal_evidence"
    __table_args__ = (UniqueConstraint("signal_id", "message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signals.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    similarity: Mapped[float] = mapped_column(Float)
    message: Mapped[Message] = relationship()


ISSUE_STATUSES = ["new", "awaiting_verification", "verified", "assigned", "in_progress", "resolved", "closed"]


class Issue(Base):
    __tablename__ = "issues"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(16), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(48), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium")  # low | medium | high | critical
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    assignee_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | signal | ai
    due_at: Mapped[datetime | None] = ts(True, False)
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    last_escalated_at: Mapped[datetime | None] = ts(True, False)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = ts()
    updated_at: Mapped[datetime] = ts()
    resolved_at: Mapped[datetime | None] = ts(True, False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    department: Mapped[Department | None] = relationship()
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_user_id])
    events: Mapped[list["IssueEvent"]] = relationship(cascade="all, delete-orphan", order_by="IssueEvent.at")
    evidence: Mapped[list["IssueEvidence"]] = relationship(cascade="all, delete-orphan")


class IssueEvidence(Base):
    __tablename__ = "issue_evidence"
    __table_args__ = (UniqueConstraint("issue_id", "message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    message: Mapped[Message] = relationship()


class IssueEvent(Base):
    __tablename__ = "issue_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = ts()
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(24))  # created | status | assign | comment | escalation | priority
    from_value: Mapped[str | None] = mapped_column(String(120))
    to_value: Mapped[str | None] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[User | None] = relationship()


class SecurityIncident(Base):
    """A *potential* incident flagged for human verification. Never an accusation or a decision."""
    __tablename__ = "security_incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    domain: Mapped[str] = mapped_column(String(16), index=True)  # conduct | scam
    kind: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))  # low | medium | high
    confidence: Mapped[float] = mapped_column(Float)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    subject_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    summary: Mapped[str] = mapped_column(Text)
    rationale: Mapped[dict] = mapped_column(JSON, default=dict)
    message_ids: Mapped[list] = mapped_column(JSON, default=list)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    # flagged | under_review | confirmed | false_positive | referred
    status: Mapped[str] = mapped_column(String(16), default="flagged", index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = ts()
    updated_at: Mapped[datetime] = ts()
    conversation: Mapped[Conversation] = relationship()
    department: Mapped[Department | None] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notif_user_read", "user_id", "read_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))  # query | signal | issue | escalation | security | sync | digest
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str | None] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(16), default="info")  # info | attention | critical
    dedupe_key: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = ts()
    read_at: Mapped[datetime | None] = ts(True, False)


# ---------------------------------------------------------------- operations
class SyncRun(Base):
    __tablename__ = "sync_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(String(16))  # initial | incremental | scheduled | manual | webhook
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | success | partial | error
    started_at: Mapped[datetime] = ts()
    finished_at: Mapped[datetime | None] = ts(True, False)
    conversations_scanned: Mapped[int] = mapped_column(Integer, default=0)
    messages_new: Mapped[int] = mapped_column(Integer, default=0)
    messages_updated: Mapped[int] = mapped_column(Integer, default=0)
    messages_skipped: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)


class GraphSubscription(Base):
    __tablename__ = "graph_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    graph_subscription_id: Mapped[str] = mapped_column(String(128), unique=True)
    resource: Mapped[str] = mapped_column(Text)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"))
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = ts()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = ts()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    target_type: Mapped[str | None] = mapped_column(String(48))
    target_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64))
    user: Mapped[User | None] = relationship()


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)  # sha256 of the opaque cookie token
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = ts()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    auth_method: Mapped[str] = mapped_column(String(16))  # entra | demo
    csrf_token: Mapped[str] = mapped_column(String(64))
    claims: Mapped[dict] = mapped_column(JSON, default=dict)
    user: Mapped[User] = relationship()


class TokenCache(Base):
    __tablename__ = "token_caches"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    encrypted: Mapped[str] = mapped_column(Text)
    granted_scopes: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = ts()


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
