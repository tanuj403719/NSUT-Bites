"""Creates a NEW local demo operator account, only when you explicitly ask for it.

- It never promotes an existing account (an email that already exists is refused).
- The password is typed in privately (not shown, not stored in code, not printed).
- The account is NOT marked as email- or campus-verified.

Run from the backend folder (you will be asked for the password twice):
    uv run python -m app.scripts.create_demo_operator --email demo-operator@example.com --i-approve
"""

import argparse
import getpass

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.campus import Campus
from app.models.user import User

MIN_PASSWORD_LENGTH = 15  # same rule as student registration


# Reads the command-line options.
def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a NEW local demo operator account (explicit approval required).")
    parser.add_argument("--email", required=True, help="Email for the NEW operator account")
    parser.add_argument("--full-name", default="Demo Operator", help="Display name (default: Demo Operator)")
    parser.add_argument("--campus-slug", default="nsut", help="Campus of the operator (default: nsut)")
    parser.add_argument("--i-approve", action="store_true", help="Required: confirms you approve creating an operator")
    return parser.parse_args()


# Asks for the password twice without showing it; returns it only if both match and it is long enough.
def _ask_password() -> str:
    password = getpass.getpass("New operator password (at least 15 characters): ")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit("Password too short. Nothing was created.")
    if getpass.getpass("Type it again: ") != password:
        raise SystemExit("Passwords do not match. Nothing was created.")
    return password


# Creates the operator account if every check passes; prints what happened.
def main() -> None:
    args = _parse_args()
    if not args.i_approve:
        raise SystemExit("Refused: add --i-approve to confirm you want to create an operator account.")
    email = args.email.strip().lower()
    with SessionLocal() as db:
        campus = db.scalar(select(Campus).where(Campus.slug == args.campus_slug))
        if campus is None:
            raise SystemExit(f"Campus '{args.campus_slug}' not found. Nothing was created.")
        if db.scalar(select(User.id).where(func.lower(User.email) == email)) is not None:
            raise SystemExit("An account with this email already exists. Existing accounts are never promoted.")
        password_hash = hash_password(_ask_password())
        db.add(User(campus_id=campus.id, full_name=args.full_name.strip() or "Demo Operator", email=email,
                    password_hash=password_hash, role="operator"))
        db.commit()
    print(f"Created a NEW demo operator account for campus '{args.campus_slug}'. Log in with that email and password.")


if __name__ == "__main__":
    main()
