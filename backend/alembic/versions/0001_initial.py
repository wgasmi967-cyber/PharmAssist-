"""Relational prototype state and authenticated identities.

Revision ID: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("application_state", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("imported", sa.Boolean, nullable=False), sa.Column("meta", sa.JSON, nullable=False))
    op.create_table("employees", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nom", sa.String(100), nullable=False, unique=True),
        sa.Column("role", sa.String(100), nullable=False), sa.Column("qualifie", sa.Boolean, nullable=False),
        sa.Column("heures_semaine", sa.Integer, nullable=False), sa.Column("jours_conge_restants", sa.Integer, nullable=False),
        sa.Column("baseline_balance", sa.Integer, nullable=False), sa.Column("disponibilites", sa.JSON, nullable=False))
    op.create_table("planning_slots", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("scope", sa.String(12), nullable=False), sa.Column("jour", sa.String(16), nullable=False),
        sa.Column("shift", sa.String(16), nullable=False), sa.UniqueConstraint("scope", "jour", "shift"))
    op.create_table("planning_assignments",
        sa.Column("slot_id", sa.Integer, sa.ForeignKey("planning_slots.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id")), sa.Column("label", sa.String(150), nullable=False))
    op.create_table("absences", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("scope", sa.String(12), nullable=False), sa.Column("position", sa.Integer, nullable=False),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("date", sa.String(10), nullable=False), sa.Column("type", sa.String(30), nullable=False),
        sa.Column("statut", sa.String(20), nullable=False),
        sa.Column("replacement_id", sa.Integer, sa.ForeignKey("employees.id")), sa.Column("motif_refus", sa.Text),
        sa.UniqueConstraint("scope", "employee_id", "date"))
    op.create_table("notifications", sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("destinataire", sa.String(100), nullable=False), sa.Column("message", sa.Text, nullable=False),
        sa.Column("type", sa.String(20), nullable=False), sa.Column("timestamp", sa.String(20), nullable=False),
        sa.Column("lu", sa.Boolean, nullable=False))
    op.create_table("actions", sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("timestamp", sa.String(20), nullable=False), sa.Column("action", sa.String(60), nullable=False),
        sa.Column("details", sa.JSON, nullable=False))
    op.create_table("users", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(100), nullable=False, unique=True), sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employees.id"), unique=True),
        sa.CheckConstraint("role IN ('manager', 'employee')"),
        sa.CheckConstraint("role = 'manager' OR employee_id IS NOT NULL"))
    op.create_table("login_sessions", sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False), sa.Column("conversation", sa.JSON, nullable=False))
    for table, columns in {"planning_slots": ["scope"], "planning_assignments": ["employee_id"],
        "absences": ["scope", "employee_id", "statut"], "notifications": ["destinataire"],
        "actions": ["action"], "login_sessions": ["user_id", "expires"]}.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for name in ["login_sessions", "users", "actions", "notifications", "absences", "planning_assignments", "planning_slots", "employees", "application_state"]:
        op.drop_table(name)
