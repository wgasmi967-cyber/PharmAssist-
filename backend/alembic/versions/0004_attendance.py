"""QR challenges and actual attendance records."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attendance_qr_challenges",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("pharmacy_id", sa.Integer, sa.ForeignKey("application_state.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_attendance_qr_challenges_expires_at", "attendance_qr_challenges", ["expires_at"])
    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("planned_shift", sa.String(24)),
        sa.Column("planned_start", sa.DateTime(timezone=True)),
        sa.Column("planned_end", sa.DateTime(timezone=True)),
        sa.Column("clock_in_at", sa.DateTime(timezone=True)),
        sa.Column("clock_out_at", sa.DateTime(timezone=True)),
        sa.Column("start_challenge", sa.String(64)),
        sa.Column("finish_challenge", sa.String(64)),
        sa.Column("validated_at", sa.DateTime(timezone=True)),
        sa.Column("validator_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.UniqueConstraint("employee_id", "planned_shift"),
        sa.UniqueConstraint("employee_id", "start_challenge"),
        sa.UniqueConstraint("employee_id", "finish_challenge"),
        sa.CheckConstraint("clock_out_at IS NULL OR (clock_in_at IS NOT NULL AND clock_out_at > clock_in_at)"),
        sa.CheckConstraint("validated_at IS NULL OR clock_out_at IS NOT NULL"),
    )
    op.create_index("ix_attendance_records_employee_id", "attendance_records", ["employee_id"])
    op.create_index("ix_attendance_records_day", "attendance_records", ["day"])
    op.create_index("uq_attendance_open", "attendance_records", ["employee_id"], unique=True,
                    postgresql_where=sa.text("clock_in_at IS NOT NULL AND clock_out_at IS NULL"))


def downgrade():
    op.drop_table("attendance_records")
    op.drop_table("attendance_qr_challenges")
