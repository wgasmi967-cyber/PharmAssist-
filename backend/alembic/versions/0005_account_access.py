"""Manager-issued employee activation and recovery links."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("users", "password_hash", existing_type=sa.Text(), nullable=True)
    op.add_column("users", sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("access_token_hash", sa.String(64)))
    op.add_column("users", sa.Column("access_token_expires", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_users_access_token_hash", "users", ["access_token_hash"])


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM users WHERE NOT enabled OR password_hash IS NULL) THEN
                RAISE EXCEPTION 'Downgrade would lose disabled or pending account state';
            END IF;
        END $$;
    """)
    op.drop_constraint("uq_users_access_token_hash", "users", type_="unique")
    op.drop_column("users", "access_token_expires")
    op.drop_column("users", "access_token_hash")
    op.drop_column("users", "enabled")
    op.alter_column("users", "password_hash", existing_type=sa.Text(), nullable=False)
