"""Recover a manager account through trusted operator access."""

import argparse
import getpass

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.entities import User
from app.services.accounts import replace_password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    args = parser.parse_args()
    password = getpass.getpass("New password (12–256 characters): ")
    if not 12 <= len(password) <= 256:
        parser.error("Use 12–256 password characters")
    if password != getpass.getpass("Confirm new password: "):
        parser.error("Passwords do not match")
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.username == args.username, User.role == "manager").with_for_update())
        if user is None:
            parser.error("Manager account not found")
        replace_password(db, user, password, "manager_password_recovered")
    print("Manager password reset; previous sessions revoked")


if __name__ == "__main__":
    main()
