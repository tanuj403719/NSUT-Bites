from app.core.config import settings
from app.integrations.email.base import EmailSender
from app.integrations.email.smtp_sender import SmtpEmailSender, UnconfiguredEmailSender


# Builds the app's email sender from backend/.env: SMTP when SMTP_HOST and SMTP_FROM_EMAIL are set,
# otherwise a sender that always refuses (registration then answers "email verification is not set up").
def build_email_sender() -> EmailSender:
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        return UnconfiguredEmailSender()
    password = settings.SMTP_PASSWORD.get_secret_value() if settings.SMTP_PASSWORD else None
    return SmtpEmailSender(
        host=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        from_email=settings.SMTP_FROM_EMAIL,
        security=settings.SMTP_SECURITY,
        username=settings.SMTP_USERNAME,
        password=password,
        timeout_seconds=settings.SMTP_TIMEOUT_SECONDS,
    )
