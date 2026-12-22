from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.user_schema import UserResponse


# Turns an email into one standard form (trimmed, lowercase) for lookups and duplicate checks.
def normalize_email(email: str) -> str:
    return email.strip().lower()


# Data a student sends to create an account. Unknown fields (like role) are rejected.
class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    # Passwords are never trimmed or cut; they are used exactly as typed.
    password: str = Field(min_length=15, max_length=128)
    campus_slug: str = Field(min_length=1, max_length=100)

    # Removes outer spaces from the name and rejects blank names.
    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("full_name must not be blank")
        return value

    # Lowercases the email so "A@x.com" and "a@x.com" are the same account.
    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return normalize_email(value)

    # Cleans the campus slug and rejects blank values.
    @field_validator("campus_slug")
    @classmethod
    def clean_campus_slug(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("campus_slug must not be blank")
        return value


# Data a student sends to log in.
class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # The max length stops people from sending huge passwords to slow the server down.
    password: str = Field(min_length=1, max_length=128)

    # Lowercases the email so login matches registration.
    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return normalize_email(value)


# What the server returns after a successful login.
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the token expires


# ---------- Email-verified registration (Task 09B) ----------

# Step 1 uses RegisterRequest (name, email, password, campus). No user is created by it.


# Answer to step 1 and to a resend: an opaque challenge id and timing facts. Never contains the code.
class RegisterChallengeResponse(BaseModel):
    challenge_id: str
    email: str  # the normalized address the code was sent to (the student just typed it)
    expires_in: int  # seconds until the current code stops working
    resend_available_in: int  # seconds until a new code may be requested
    resends_left: int  # how many more codes this sign-up may send


# Step 2: the challenge id and the six-digit code from the email.
class RegisterVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=20, max_length=64)
    otp: str = Field(pattern=r"^\d{6}$")


# Asking for a replacement code for one challenge.
class RegisterResendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=20, max_length=64)


# Answer to a successful verification: the new verified account and a normal NSUT Bites access token.
class RegisterVerifyResponse(TokenResponse):
    user: UserResponse
