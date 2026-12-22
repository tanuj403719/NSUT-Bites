from dataclasses import dataclass
from typing import Protocol


# One plain-text email to send. It is built by the registration service and never logged.
@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str


# Raised when an email could not be delivered. The message never contains the email body or a code.
class EmailDeliveryError(Exception):
    pass


# Raised when no email sender is configured (no SMTP settings). Nothing is ever pretended to be sent.
class EmailNotConfiguredError(EmailDeliveryError):
    pass


# What every email sender offers. Tests inject a fake one; the app uses SMTP.
class EmailSender(Protocol):
    # True when this sender can really deliver email.
    @property
    def is_configured(self) -> bool: ...

    # Delivers one email, or raises EmailDeliveryError. Returning normally means the server accepted it.
    def send(self, email: OutgoingEmail) -> None: ...
