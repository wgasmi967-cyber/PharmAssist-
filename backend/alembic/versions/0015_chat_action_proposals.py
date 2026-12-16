"""Require confirmation for agent planning and leave changes."""

from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("chat_action_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("operation", sa.String(50), nullable=False),
        sa.Column("arguments", sa.JSON, nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True)),
        sa.Column("result", sa.JSON))
    op.create_index("ix_chat_action_proposals_user_id", "chat_action_proposals", ["user_id"])


def downgrade():
    op.drop_index("ix_chat_action_proposals_user_id", table_name="chat_action_proposals")
    op.drop_table("chat_action_proposals")
