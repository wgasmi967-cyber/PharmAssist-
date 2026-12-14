"""Allow multiple sessions per shift and retain the original QR timestamps."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TABLE = "attendance_records"
SHIFT_UNIQUE = "attendance_records_employee_id_planned_shift_key"
SHIFT_INDEX = "ix_attendance_records_employee_id_planned_shift"


def upgrade():
    op.drop_constraint(SHIFT_UNIQUE, TABLE, type_="unique")
    op.create_index(SHIFT_INDEX, TABLE, ["employee_id", "planned_shift"])
    op.add_column(TABLE, sa.Column("original_clock_in_at", sa.DateTime(timezone=True)))
    op.add_column(TABLE, sa.Column("original_clock_out_at", sa.DateTime(timezone=True)))
    op.execute("""
        WITH punches AS (
            SELECT (details ->> 'attendance_id')::integer AS attendance_id,
                   min((details ->> 'at')::timestamptz) FILTER (WHERE action = 'attendance_start') AS start_at,
                   min((details ->> 'at')::timestamptz) FILTER (WHERE action = 'attendance_finish') AS finish_at
            FROM audit_events
            WHERE action IN ('attendance_start', 'attendance_finish')
            GROUP BY 1
        )
        UPDATE attendance_records AS attendance
        SET original_clock_in_at = punches.start_at, original_clock_out_at = punches.finish_at
        FROM punches
        WHERE attendance.id = punches.attendance_id
    """)


def downgrade():
    op.create_unique_constraint(SHIFT_UNIQUE, TABLE, ["employee_id", "planned_shift"])
    op.drop_index(SHIFT_INDEX, table_name=TABLE)
    op.drop_column(TABLE, "original_clock_out_at")
    op.drop_column(TABLE, "original_clock_in_at")
