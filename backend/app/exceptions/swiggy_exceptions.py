# Errors for the Swiggy integration. None of them carry tokens or raw upstream responses.


# Base class: every Swiggy-related problem is one of these.
class SwiggyError(Exception):
    pass


# Swiggy rejected us because we have no valid Swiggy OAuth access token.
class SwiggyAuthRequiredError(SwiggyError):
    pass


# Swiggy did not answer in time.
class SwiggyTimeoutError(SwiggyError):
    pass


# We could not reach Swiggy (network error, server error).
class SwiggyUnavailableError(SwiggyError):
    pass


# Swiggy answered, but the answer was not in the format the docs describe.
class SwiggyInvalidResponseError(SwiggyError):
    pass


# Swiggy ran the tool but reported a failure (isError or success=false).
class SwiggyToolError(SwiggyError):
    pass


# Our code tried to call a tool that is not on the read-only allow-list.
class SwiggyToolNotAllowedError(SwiggyError):
    pass


# Raised when the local Swiggy login attempt fails: wrong/missing state, expired or reused
# attempt, or Swiggy sent back an authorization error. The message never contains codes or tokens.
class SwiggyAuthorizationError(SwiggyError):
    pass


# Raised when a food query needs a Swiggy account that the student has not connected (or it expired).
class SwiggyConnectionRequiredError(SwiggyError):
    pass


# Raised when another student's Swiggy login is already in progress (there is one local callback port).
class SwiggyConnectionBusyError(SwiggyError):
    pass


# Raised when connecting is attempted outside the local development environment.
class SwiggyConnectNotAllowedError(SwiggyError):
    pass


# Raised when an order reference is unknown, expired, or belongs to somebody else (all look the same).
class SwiggyOrderReferenceError(SwiggyError):
    pass


# Raised when the student has no saved Swiggy address, which order history needs to resolve a location.
class SwiggyNoAddressError(SwiggyError):
    pass
