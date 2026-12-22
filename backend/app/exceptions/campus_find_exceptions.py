"""Errors raised by Campus Finds and Repeat-3 verification.

Each error carries a short, safe reason code (never order ids, addresses or other provider data).
"""


# Base class: every Campus Finds problem is one of these.
class CampusFindError(Exception):
    # Stores the safe reason code and a plain-English message.
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# The review does not exist, or the current student is not allowed to see it (both look the same).
class CampusFindNotFoundError(CampusFindError):
    # Uses one generic message so nothing is revealed about other students' reviews.
    def __init__(self) -> None:
        super().__init__("CAMPUS_FIND_NOT_FOUND", "Campus Find not found")


# The student already has a review for this dish from this restaurant.
class DuplicateCampusFindError(CampusFindError):
    # Explains that the existing review should be edited instead.
    def __init__(self) -> None:
        super().__init__(
            "DUPLICATE_CAMPUS_FIND",
            "You already have a review for this dish from this restaurant. Edit it instead of creating a new one.",
        )


# The selected purchase cannot be used (not delivered, wrong identity, dish missing, unclear money, ...).
class PurchaseNotVerifiableError(CampusFindError):
    pass


# The student asked to re-verify too soon after the last attempt.
class VerificationCooldownError(CampusFindError):
    # Remembers how many seconds the student should wait.
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            "VERIFICATION_COOLDOWN",
            f"Please wait {retry_after_seconds} seconds before checking again.",
        )
        self.retry_after_seconds = retry_after_seconds


# The review cannot be re-verified in the current mode (for example a mock review, or live data in mock mode).
class VerificationNotPossibleError(CampusFindError):
    pass


# A student tried to mark their own review as helpful.
class SelfVoteNotAllowedError(CampusFindError):
    # Explains that only other students can vote.
    def __init__(self) -> None:
        super().__init__("SELF_VOTE_NOT_ALLOWED", "You cannot mark your own review as helpful.")


# The review is still pending (not Repeat-3 verified), so it cannot receive helpful votes yet.
class CampusFindNotPublishedError(CampusFindError):
    # Explains that only published, repeat-verified reviews can be voted on.
    def __init__(self) -> None:
        super().__init__(
            "CAMPUS_FIND_NOT_PUBLISHED", "Only published, repeat-verified reviews can be marked as helpful."
        )
