# Business errors for email-verified registration. Controllers turn them into HTTP answers.
# None of them ever carries a code, a password or a digest.


# Base class for every sign-up verification problem.
class RegistrationError(Exception):
    pass


# Email verification is not set up on this server (no EMAIL_OTP_SECRET or no SMTP sender).
class RegistrationUnavailableError(RegistrationError):
    pass


# The challenge id is unknown, already used, or too old (all look the same on purpose).
class ChallengeNotFoundError(RegistrationError):
    pass


# The current code's time ran out; a new code can be requested.
class OtpExpiredError(RegistrationError):
    pass


# The typed code is wrong. attempts_left says how many tries remain for this sign-up.
class IncorrectOtpError(RegistrationError):
    # Keeps the number of tries left.
    def __init__(self, attempts_left: int) -> None:
        super().__init__("Incorrect code")
        self.attempts_left = attempts_left


# Too many wrong codes for this sign-up: it is locked and the student must start again.
class TooManyOtpAttemptsError(RegistrationError):
    pass


# A new code was asked for too soon after the last one.
class ResendCooldownError(RegistrationError):
    # Keeps how many seconds remain before a resend is allowed.
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Resend cooldown")
        self.retry_after_seconds = retry_after_seconds


# Too many sends or wrong codes for this email or this client IP in the current window.
# retry_after_seconds is None when waiting does not help (for example this sign-up used all its resends).
class OtpRateLimitedError(RegistrationError):
    # Keeps how long to wait, when known.
    def __init__(self, retry_after_seconds: int | None) -> None:
        super().__init__("Too many verification requests")
        self.retry_after_seconds = retry_after_seconds
