import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

Latitude = Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]

LOCATION_NOTE = (
    "Proposed prototype pickup location configured in NSUT Bites. "
    "It is not a university-approved or Swiggy-approved delivery location."
)


# What an operator sends to create a pickup point. The campus is NOT accepted: it comes from the login.
class PickupPointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    latitude: Latitude
    longitude: Longitude

    # Trims the name and refuses one that is only spaces.
    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned

    # Trims the description; an empty description is stored as "no description".
    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


# A pickup point as students and operators see it.
class PickupPointResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    latitude: float
    longitude: float
    is_active: bool
    location_note: str = LOCATION_NOTE
    created_at: datetime


# The active pickup points of the student's campus.
class PickupPointListResponse(BaseModel):
    items: list[PickupPointResponse]
    count: int
