"""HR document metadata and administrative requests."""

from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("document_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("requested_by", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('OPEN', 'COMPLETED', 'CANCELLED')"))
    op.create_index("ix_document_requests_employee_id", "document_requests", ["employee_id"])
    op.create_table("documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id")),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("original_filename", sa.String(200), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("storage_key", sa.String(100), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(40), nullable=False),
        sa.Column("file_size", sa.Integer, nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("previous_document_id", sa.Integer, sa.ForeignKey("documents.id"), unique=True),
        sa.Column("document_request_id", sa.Integer, sa.ForeignKey("document_requests.id")),
        sa.Column("absence_id", sa.Integer, sa.ForeignKey("absences.id")),
        sa.Column("attendance_correction_id", sa.Integer, sa.ForeignKey("attendance_correction_proposals.id")),
        sa.Column("employee_visible", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("uploaded_by", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("rejection_reason", sa.Text),
        sa.CheckConstraint("status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'ARCHIVED')"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("file_size > 0"),
        sa.CheckConstraint("employee_id IS NOT NULL OR employee_visible = false"))
    op.create_index("ix_documents_employee_id", "documents", ["employee_id"])
    op.create_index("ix_documents_document_request_id", "documents", ["document_request_id"])
    op.create_index("ix_documents_employee_category_status", "documents", ["employee_id", "category", "status"])
    op.create_index("ix_documents_uploaded_at", "documents", ["uploaded_at"])
    op.execute("CREATE INDEX ix_documents_title_search ON documents (lower(title) text_pattern_ops)")
    op.execute("CREATE INDEX ix_documents_filename_search ON documents (lower(original_filename) text_pattern_ops)")


def downgrade():
    op.drop_table("documents")
    op.drop_table("document_requests")
