"""Manager decisions on verified additional attendance duration."""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attendance_additional_hours",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("eligible_seconds", sa.Integer, nullable=False),
        sa.Column("approved_seconds", sa.Integer, nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("reviewer_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("approved_seconds >= 0 AND approved_seconds <= eligible_seconds"),
    )
    op.create_index("ix_additional_hours_employee_day", "attendance_additional_hours", ["employee_id", "day"])
    op.create_index("uq_additional_hours_active", "attendance_additional_hours", ["employee_id", "day"],
                    unique=True, postgresql_where=sa.text("superseded_at IS NULL"))


def downgrade():
    op.drop_table("attendance_additional_hours")
