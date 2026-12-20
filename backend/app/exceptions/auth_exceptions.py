# Business errors raised by services. Controllers turn them into HTTP responses.


# Raised when an email is already used by another account.
class EmailAlreadyRegisteredError(Exception):
    pass


# Raised when the campus slug does not match any campus.
class CampusNotFoundError(Exception):
    pass


# Raised when the campus exists but is switched off.
class CampusInactiveError(Exception):
    pass


# Raised when email/password is wrong or the account is inactive.
class InvalidCredentialsError(Exception):
    pass


# Raised when a token is missing details, expired, tampered with, or the user is unusable.
class InvalidTokenError(Exception):
    pass
