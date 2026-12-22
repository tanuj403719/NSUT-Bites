from app.integrations.email.base import EmailSender
from app.integrations.email.factory import build_email_sender


# FastAPI dependency: the email sender for this request (tests replace it with a fake sender).
def get_email_sender() -> EmailSender:
    return build_email_sender()
