"""Deletes expired email sign-up challenges and old abuse-limit events. Nothing else is touched (never users).

Run from backend/:  uv run python -m app.scripts.cleanup_pending_registrations
The app also runs the same cleanup automatically whenever a new sign-up starts.
"""

from app.core.database import SessionLocal
from app.integrations.email.factory import build_email_sender
from app.services.registration_service import RegistrationService


# Runs one cleanup and prints only how many rows were removed (no emails or other personal data).
def main() -> None:
    with SessionLocal() as db:
        challenges, events = RegistrationService(db, build_email_sender(), "cleanup-script").cleanup_expired()
    print(f"Removed {challenges} expired sign-up challenge(s) and {events} old rate-limit event(s).")


if __name__ == "__main__":
    main()
