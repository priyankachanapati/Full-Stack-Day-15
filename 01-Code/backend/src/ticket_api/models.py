from datetime import UTC, datetime
from typing import get_args

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ticket_api.database import Base
from ticket_api.schemas import Category


def utc_now() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator):
    """SQLite drops time zones, so values are stored and returned as UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value else None


CATEGORIES = get_args(Category)  # the allowed values are defined once, in schemas.py
CATEGORY_SQL = ",".join(f"'{c}'" for c in CATEGORIES)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('employee','agent')", "ck_user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="employee")


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint("status IN ('open','in_progress','resolved','closed')", "ck_ticket_status"),
        CheckConstraint("priority IN ('low','medium','high')", "ck_ticket_priority"),
        CheckConstraint(f"category IN ({CATEGORY_SQL})", "ck_ticket_category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    category: Mapped[str] = mapped_column(String(20), default="other", server_default="other")
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    requester: Mapped[User] = relationship()
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="ticket", order_by="Comment.id", cascade="all, delete-orphan"
    )


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    ticket: Mapped[Ticket] = relationship(back_populates="comments")
    author: Mapped[User] = relationship()

    @property
    def author_name(self) -> str:
        return self.author.name


class TriageLog(Base):
    """One AI triage request and the human decision about it. No ticket text, no PII."""

    __tablename__ = "ai_triage_log"
    __table_args__ = (
        CheckConstraint("status IN ('ok','unavailable','skipped')", "ck_triage_status"),
        CheckConstraint(
            "decision IS NULL OR decision IN ('accepted','edited','rejected','manual')",
            "ck_triage_decision",
        ),
    )

    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    error_kind: Mapped[str | None] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    emails_masked: Mapped[int] = mapped_column(Integer, default=0)
    phones_masked: Mapped[int] = mapped_column(Integer, default=0)
    suggested_category: Mapped[str | None] = mapped_column(String(20))
    suggested_priority: Mapped[str | None] = mapped_column(String(10))
    suggested_reply_sha256: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[float | None] = mapped_column(Float)
    decision: Mapped[str | None] = mapped_column(String(20))
    final_category: Mapped[str | None] = mapped_column(String(20))
    final_priority: Mapped[str | None] = mapped_column(String(10))
    reply_changed: Mapped[bool | None] = mapped_column(Boolean)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class AgentAction(Base):
    """A write the Ticket Assistant proposed. Only the signed-in person can approve it, and an
    approval is used once, for exactly this ticket and this comment text (Day 15)."""

    __tablename__ = "agent_actions"
    __table_args__ = (
        CheckConstraint("tool = 'add_comment'", "ck_agent_action_tool"),
        CheckConstraint(
            "status IN ('pending','approved','rejected','executed','expired')",
            "ck_agent_action_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(32), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    tool: Mapped[str] = mapped_column(String(30), default="add_comment")
    body: Mapped[str] = mapped_column(Text)
    body_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id"))


class AgentToolCall(Base):
    """One tool call made through the MCP server or the agent: what was asked, what happened.
    Arguments are stored redacted: comment text only as length and hash."""

    __tablename__ = "agent_tool_calls"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ok','denied','invalid','not_found','error','approval_required','paused')",
            "ck_agent_tool_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(32), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[str] = mapped_column(String(20))
    tool: Mapped[str] = mapped_column(String(40))
    arguments: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    approval: Mapped[str] = mapped_column(String(30))
    error: Mapped[str | None] = mapped_column(String(200))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    wrote: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
