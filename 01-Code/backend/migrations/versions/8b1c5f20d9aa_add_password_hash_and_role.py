"""add password hash and role to users

Revision ID: 8b1c5f20d9aa
Revises: 61f6566ac67c
"""

import sqlalchemy as sa
from alembic import op

revision = "8b1c5f20d9aa"
down_revision = "61f6566ac67c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing users get an empty hash, which never verifies, so they cannot sign in.
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("password_hash", sa.String(255), nullable=False, server_default="")
        )
        batch.add_column(
            sa.Column("role", sa.String(20), nullable=False, server_default="employee")
        )
        batch.create_check_constraint("ck_user_role", "role IN ('employee','agent')")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_user_role", type_="check")
        batch.drop_column("role")
        batch.drop_column("password_hash")
