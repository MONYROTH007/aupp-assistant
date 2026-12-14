"""Create an admin user, or promote an existing user to admin.

Usage (from backend/):
    python -m app.scripts.create_admin --email admin@example.com --password "..." --name "Admin"
"""

import argparse
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from app.database import SessionLocal
from app.models import User, UserRole
from app.security import hash_password

MIN_PASSWORD_LENGTH = 8


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or promote an AUPP Assistant admin.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", default="Administrator")
    args = parser.parse_args()

    try:
        email = validate_email(args.email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        print(f"Invalid email: {exc}", file=sys.stderr)
        return 1

    if len(args.password) < MIN_PASSWORD_LENGTH:
        print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        return 1

    try:
        password_hash = hash_password(args.password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = UserRole.admin
            user.password_hash = password_hash
            action = "Promoted existing user to admin and reset password"
        else:
            user = User(
                email=email,
                full_name=args.name,
                password_hash=password_hash,
                role=UserRole.admin,
            )
            db.add(user)
            action = "Created admin"
        db.commit()

    print(f"{action}: {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
