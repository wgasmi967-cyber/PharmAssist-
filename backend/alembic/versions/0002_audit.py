"""Durable business audit independent of application resets."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("audit_events", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("action", sa.String(60), nullable=False),
                    sa.Column("actor", sa.JSON, nullable=False),
                    sa.Column("details", sa.JSON, nullable=False))


def downgrade():
    op.drop_table("audit_events")
