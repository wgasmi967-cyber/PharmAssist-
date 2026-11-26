"""Explicit local provisioning; no default accounts or passwords."""
import argparse
import getpass
import os
from sqlalchemy import select
from app.core.auth import passwords
from app.db.session import SessionLocal
from app.models.entities import User, Employee


def create_user(db, username, password, role, employee_id=None):
    if len(password) < 12:
        raise ValueError("Use at least 12 password characters")
    if role == "employee" and (employee_id is None or not db.get(Employee, employee_id)):
        raise ValueError("Employee role requires an existing --employee-id")
    if db.scalar(select(User).where(User.username == username)):
        raise ValueError("Username already exists")
    db.add(User(username=username, password_hash=passwords.hash(password), role=role, employee_id=employee_id))
    from app.services.audit import record
    record(db, "user_created", {"username": username, "role": role, "employee_id": employee_id})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--role", choices=["manager", "employee"], required=True)
    parser.add_argument("--employee-id", type=int)
    args = parser.parse_args()
    password = os.getenv("PHARMASSIST_USER_PASSWORD") or getpass.getpass("Password (12+ characters): ")
    with SessionLocal.begin() as db:
        create_user(db, args.username, password, args.role, args.employee_id)
    print("Account created")
