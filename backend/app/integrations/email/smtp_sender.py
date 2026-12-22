import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Literal

from app.integrations.email.base import EmailDeliveryError, EmailNotConfiguredError, OutgoingEmail

logger = logging.getLogger("uvicorn.error")


# Sends email through an SMTP server over TLS only: STARTTLS (port 587) or implicit TLS (port 465).
# Certificates and host names are always checked (ssl.create_default_context). There is no plain-text mode,
# and if the server does not offer STARTTLS the send fails instead of continuing unencrypted.
class SmtpEmailSender:
    # Keeps the server settings. The password is only used for the SMTP login and never logged.
    def __init__(
        self,
        host: str,
        port: int,
        from_email: str,
        security: Literal["starttls", "ssl"],
        username: str | None = None,
        password: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._host = host
        self._port = port
        self._from_email = from_email
        self._security = security
        self._username = username
        self._password = password
        self._timeout_seconds = timeout_seconds

    # SMTP is configured whenever this object exists.
    @property
    def is_configured(self) -> bool:
        return True

    # Builds the message and sends it. Any SMTP, TLS or network problem becomes EmailDeliveryError
    # with only the error type in it (no server text, no recipient, no body, no code).
    def send(self, email: OutgoingEmail) -> None:
        message = EmailMessage()
        message["From"] = self._from_email
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.text)
        context = ssl.create_default_context()
        try:
            if self._security == "ssl":
                server: smtplib.SMTP = smtplib.SMTP_SSL(self._host, self._port, timeout=self._timeout_seconds, context=context)
            else:
                server = smtplib.SMTP(self._host, self._port, timeout=self._timeout_seconds)
            with server:
                if self._security == "starttls":
                    server.ehlo()
                    server.starttls(context=context)  # raises if the server cannot do TLS: never sends in clear text
                    server.ehlo()
                if self._username:
                    server.login(self._username, self._password or "")
                refused = server.send_message(message)
            if refused:
                raise EmailDeliveryError("The SMTP server refused the recipient")
        except EmailDeliveryError:
            logger.warning("Email delivery failed: the SMTP server refused the recipient")
            raise
        except (smtplib.SMTPException, OSError, ssl.SSLError) as error:
            logger.warning("Email delivery failed: %s", type(error).__name__)
            raise EmailDeliveryError(f"SMTP delivery failed ({type(error).__name__})") from None


# Used when SMTP is not set up. It NEVER pretends to send: every send fails, so no account can be created
# from an email that was not delivered.
class UnconfiguredEmailSender:
    # No SMTP settings: this sender cannot deliver anything.
    @property
    def is_configured(self) -> bool:
        return False

    # Always refuses.
    def send(self, email: OutgoingEmail) -> None:
        raise EmailNotConfiguredError("No SMTP email sender is configured")
