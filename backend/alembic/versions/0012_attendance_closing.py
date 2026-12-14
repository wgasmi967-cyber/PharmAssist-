"""Monthly attendance validation and immutable closing versions."""

from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("attendance_month_validations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("month", sa.Date, nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validator_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint("employee_id", "month"))
    op.create_table("attendance_month_closings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("month", sa.Date, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closer_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reopened_at", sa.DateTime(timezone=True)),
        sa.Column("reopener_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("reopen_reason", sa.Text),
        sa.UniqueConstraint("month", "version"))


def downgrade():
    op.drop_table("attendance_month_closings")
    op.drop_table("attendance_month_validations")
