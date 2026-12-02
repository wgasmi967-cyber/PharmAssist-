"""Manager-issued temporary passwords and email login."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email", sa.String(320)))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("temporary_password_expires", sa.DateTime(timezone=True)))
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)
    op.execute("DELETE FROM login_sessions WHERE user_id IN (SELECT id FROM users WHERE google_subject IS NOT NULL)")
    op.drop_constraint("uq_users_google_subject", "users", type_="unique")
    op.drop_column("users", "google_subject")
    op.drop_constraint("uq_users_access_token_hash", "users", type_="unique")
    op.drop_column("users", "access_token_hash")
    op.drop_column("users", "access_token_expires")


def downgrade():
    op.add_column("users", sa.Column("access_token_expires", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("access_token_hash", sa.String(64)))
    op.create_unique_constraint("uq_users_access_token_hash", "users", ["access_token_hash"])
    op.add_column("users", sa.Column("google_subject", sa.String(255)))
    op.create_unique_constraint("uq_users_google_subject", "users", ["google_subject"])
    op.drop_index("uq_users_username_lower", table_name="users")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_column("users", "temporary_password_expires")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "email")
