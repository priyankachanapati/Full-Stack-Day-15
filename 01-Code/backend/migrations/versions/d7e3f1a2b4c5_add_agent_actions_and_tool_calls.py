"""Day 15: approval records for agent write actions and the tool-call log

Revision ID: d7e3f1a2b4c5
Revises: c4d2a7e19f30
"""

import sqlalchemy as sa
from alembic import op

revision = "d7e3f1a2b4c5"
down_revision = "c4d2a7e19f30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_actions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("trace_id", sa.String(32), nullable=False, index=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column(
            "ticket_id",
            sa.Integer,
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tool", sa.String(30), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("body_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False),
        sa.Column("decided_at", sa.DateTime),
        sa.Column("comment_id", sa.Integer, sa.ForeignKey("comments.id")),
        sa.CheckConstraint("tool = 'add_comment'", "ck_agent_action_tool"),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','executed','expired')",
            "ck_agent_action_status",
        ),
    )
    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("trace_id", sa.String(32), nullable=False, index=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("tool", sa.String(40), nullable=False),
        sa.Column("arguments", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("approval", sa.String(30), nullable=False),
        sa.Column("error", sa.String(200)),
        sa.Column("duration_ms", sa.Integer, nullable=False),
        sa.Column("wrote", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.CheckConstraint(
            "status IN ('ok','denied','invalid','not_found','error','approval_required','paused')",
            "ck_agent_tool_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("agent_tool_calls")
    op.drop_table("agent_actions")
