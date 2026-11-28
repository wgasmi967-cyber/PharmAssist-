"""Shift exchange requests and decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shift_exchanges",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("requester_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("recipient_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("offered", sa.String(24), nullable=False),
        sa.Column("requested", sa.String(24), nullable=False),
        sa.Column("snapshots", sa.JSON, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("decision_reason", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewer_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.CheckConstraint("requester_id <> recipient_id AND offered <> requested"),
        sa.CheckConstraint("status IN ('pending_acceptance', 'pending_approval', 'approved', 'rejected', "
                           "'declined', 'cancelled', 'expired', 'invalidated')"),
    )
    for field in ("requester_id", "recipient_id", "status"):
        op.create_index(f"ix_shift_exchanges_{field}", "shift_exchanges", [field])


def downgrade():
    op.drop_table("shift_exchanges")
