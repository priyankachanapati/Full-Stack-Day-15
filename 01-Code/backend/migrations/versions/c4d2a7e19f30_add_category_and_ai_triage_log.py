"""add ticket category and the AI triage log

Revision ID: c4d2a7e19f30
Revises: 8b1c5f20d9aa
"""

import sqlalchemy as sa
from alembic import op

revision = "c4d2a7e19f30"
down_revision = "8b1c5f20d9aa"
branch_labels = None
depends_on = None

# Fixed here on purpose: a migration must not change when the application code changes later.
CATEGORIES = "'access','hardware','software','network','facilities','other'"


def upgrade() -> None:
    # Existing tickets get "other" until an agent triages them.
    with op.batch_alter_table("tickets") as batch:
        batch.add_column(
            sa.Column("category", sa.String(20), nullable=False, server_default="other")
        )
        batch.create_check_constraint("ck_ticket_category", f"category IN ({CATEGORIES})")

    op.create_table(
        "ai_triage_log",
        sa.Column("request_id", sa.String(32), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer,
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("requested_by", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_kind", sa.String(30)),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False),
        sa.Column("output_tokens", sa.Integer, nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=False),
        sa.Column("emails_masked", sa.Integer, nullable=False),
        sa.Column("phones_masked", sa.Integer, nullable=False),
        sa.Column("suggested_category", sa.String(20)),
        sa.Column("suggested_priority", sa.String(10)),
        sa.Column("suggested_reply_sha256", sa.String(64)),
        sa.Column("confidence", sa.Float),
        sa.Column("decision", sa.String(20)),
        sa.Column("final_category", sa.String(20)),
        sa.Column("final_priority", sa.String(10)),
        sa.Column("reply_changed", sa.Boolean),
        sa.Column("decided_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("decided_at", sa.DateTime),
        sa.CheckConstraint("status IN ('ok','unavailable','skipped')", "ck_triage_status"),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('accepted','edited','rejected','manual')",
            "ck_triage_decision",
        ),
    )


def downgrade() -> None:
    op.drop_table("ai_triage_log")
    with op.batch_alter_table("tickets") as batch:
        batch.drop_constraint("ck_ticket_category", type_="check")
        batch.drop_column("category")
