"""Store attendance correction proposals and manager decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TABLE = "attendance_correction_proposals"


def upgrade():
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("attendance_records.id")),
        sa.Column("result_record_id", sa.Integer(), sa.ForeignKey("attendance_records.id")),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("planned_shift", sa.String(24)),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("clock_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clock_out_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_snapshot", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("decision_reason", sa.Text()),
        sa.CheckConstraint("kind IN ('missing_start', 'missing_finish', 'incorrect_times')",
                           name="ck_attendance_proposal_kind"),
        sa.CheckConstraint("record_id IS NOT NULL OR (planned_shift IS NOT NULL AND kind = 'missing_start')",
                           name="ck_attendance_proposal_target"),
        sa.CheckConstraint("clock_out_at > clock_in_at", name="ck_attendance_proposal_interval"),
        sa.CheckConstraint(
            "(status = 'pending' AND decided_at IS NULL AND reviewer_id IS NULL AND decision_reason IS NULL "
            "AND result_record_id IS NULL) OR "
            "(status IN ('approved', 'rejected') AND decided_at IS NOT NULL AND reviewer_id IS NOT NULL "
            "AND decision_reason IS NOT NULL AND (result_record_id IS NOT NULL) = (status = 'approved'))",
            name="ck_attendance_proposal_decision",
        ),
    )
    op.create_index("ix_attendance_correction_proposals_status_employee", TABLE, ["status", "employee_id"])


def downgrade():
    op.drop_table(TABLE)
