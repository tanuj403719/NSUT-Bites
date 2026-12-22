"""Errors raised by pickup points and Campus Drops. Each carries a short, safe reason code."""


# Base class: every pickup point or Campus Drop problem is one of these.
class CampusDropError(Exception):
    # Stores the safe reason code and a plain-English message.
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# The user is not an operator or admin, so they cannot manage pickup points or drops (HTTP 403).
class OperatorRequiredError(CampusDropError):
    # Uses one fixed message.
    def __init__(self) -> None:
        super().__init__("OPERATOR_REQUIRED", "Only campus operators or admins can do this.")


# The drop does not exist or belongs to another campus (both look the same, HTTP 404).
class CampusDropNotFoundError(CampusDropError):
    # Uses one generic message so nothing is revealed about other campuses.
    def __init__(self) -> None:
        super().__init__("CAMPUS_DROP_NOT_FOUND", "Campus Drop not found")


# The pickup point does not exist or belongs to another campus (HTTP 404).
class PickupPointNotFoundError(CampusDropError):
    # Uses one generic message.
    def __init__(self) -> None:
        super().__init__("PICKUP_POINT_NOT_FOUND", "Pickup point not found")


# The pickup point exists but is switched off, so new drops cannot use it (HTTP 409).
class PickupPointInactiveError(CampusDropError):
    # Explains why the pickup point cannot be used.
    def __init__(self) -> None:
        super().__init__("PICKUP_POINT_INACTIVE", "This pickup point is not active, so new drops cannot use it.")


# A pickup point with the same name already exists on this campus (HTTP 409).
class DuplicatePickupPointError(CampusDropError):
    # Explains the duplicate.
    def __init__(self) -> None:
        super().__init__("DUPLICATE_PICKUP_POINT", "A pickup point with this name already exists on your campus.")


# An active drop already exists for this restaurant, pickup point and pickup window (HTTP 409).
class DuplicateCampusDropError(CampusDropError):
    # Explains the duplicate.
    def __init__(self) -> None:
        super().__init__(
            "DUPLICATE_CAMPUS_DROP",
            "An active Campus Drop already exists for this restaurant, pickup point and pickup window.",
        )


# The drop's timing is not acceptable (for example the booking cutoff is already in the past) (HTTP 422).
class InvalidDropScheduleError(CampusDropError):
    pass


# Joining or leaving is no longer possible: the cutoff passed, or the drop is not open (HTTP 409).
class BookingClosedError(CampusDropError):
    pass


# Every place in the drop is taken (HTTP 409).
class CampusDropFullError(CampusDropError):
    # Explains that the drop is full.
    def __init__(self) -> None:
        super().__init__("CAMPUS_DROP_FULL", "This Campus Drop is full.")


# Finalization was requested before the booking cutoff (HTTP 409).
class CutoffNotReachedError(CampusDropError):
    # Explains that students can still join or leave.
    def __init__(self) -> None:
        super().__init__(
            "BOOKING_CUTOFF_NOT_REACHED",
            "The booking cutoff has not passed yet; students can still join or leave.",
        )


# The pickup window is already over, so the drop cannot be finalized as a delivery (HTTP 409).
class PickupWindowExpiredError(CampusDropError):
    # Explains what happened and what the operator can do.
    def __init__(self) -> None:
        super().__init__(
            "PICKUP_WINDOW_EXPIRED",
            "The scheduled pickup window has already ended, so this drop cannot be finalized for delivery. "
            "It was not locked. An operator can cancel it with an operational reason.",
        )


# The requested status change is not allowed (for example cancelling an empty-closed drop) (HTTP 409).
class InvalidDropTransitionError(CampusDropError):
    pass


# ---------- simulated menus and baskets (Task 07) ----------


# The student has not joined this drop (or has left it), so they cannot create or change a basket (HTTP 409).
class NotJoinedError(CampusDropError):
    # Explains what to do first.
    def __init__(self) -> None:
        super().__init__("NOT_JOINED", "Join this Campus Drop before creating or changing a basket.")


# A requested dish is not on THIS drop's menu (it may belong to another drop, or not exist) (HTTP 422).
class MenuItemNotInDropError(CampusDropError):
    # Uses one generic message so nothing is revealed about other drops.
    def __init__(self) -> None:
        super().__init__("MENU_ITEM_NOT_IN_THIS_DROP", "One or more menu items are not on this Campus Drop's menu.")


# A requested dish is marked unavailable, so it cannot be selected (HTTP 409).
class MenuItemUnavailableError(CampusDropError):
    # Names the unavailable dish (menu names are not private).
    def __init__(self, item_name: str) -> None:
        super().__init__("MENU_ITEM_UNAVAILABLE", f"'{item_name}' is currently unavailable.")


# Only a basket with at least one item can be confirmed (HTTP 409).
class EmptyBasketError(CampusDropError):
    # Explains what to do first.
    def __init__(self) -> None:
        super().__init__("BASKET_EMPTY", "Add at least one item to your basket before confirming it.")
