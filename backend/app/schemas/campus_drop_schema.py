import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import settings
from app.models.campus_drop import MAX_DELIVERY_FEE_PAISE

DropStatus = Literal["open", "locked", "closed_empty", "cancelled"]
RestaurantSource = Literal["demo", "operator_configured", "swiggy_live"]
PositiveCount = Annotated[int, Field(strict=True, ge=1)]

SIMULATION_NOTICE = (
    "Simulated delivery: this pickup slot is coordinated by NSUT Bites only. Joining shows ordering intent; "
    "it is not an order or a payment. No Swiggy order, restaurant agreement or delivery partner is arranged "
    "by this prototype."
)
DELIVERY_FEE_NOTE = (
    "estimated_delivery_fee_paise is a hypothetical consolidated delivery cost for the whole group, used only to "
    "simulate cost sharing. It is not a Swiggy quote, not an actual delivery charge and not a guaranteed saving."
)
TARGET_NOTE = (
    "target_participants is an efficiency goal, not a minimum. The drop goes ahead with every student who "
    "joined, even if only one joined."
)


# Removes outer spaces (and repeated inner spaces) and refuses a blank value.
def _clean_text(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("must not be blank")
    return cleaned


# What an operator sends to create a drop. Campus, status, restaurant source, counts and the creator are
# NOT accepted: the backend sets them. Times must include a time zone (for example +05:30 or Z).
class CampusDropCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    pickup_point_id: uuid.UUID
    restaurant_id: str = Field(min_length=1, max_length=100)
    restaurant_name: str = Field(min_length=1, max_length=200)
    booking_cutoff: AwareDatetime
    pickup_start: AwareDatetime
    pickup_end: AwareDatetime
    target_participants: PositiveCount
    capacity: PositiveCount
    # Optional hypothetical group delivery cost in paise (6000 = Rs 60). If left out, the configured default is used.
    estimated_delivery_fee_paise: Annotated[int, Field(strict=True, ge=0, le=MAX_DELIVERY_FEE_PAISE)] | None = None

    # Trims text fields and refuses blank ones.
    @field_validator("title", "restaurant_id", "restaurant_name")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _clean_text(value)

    # Converts every time to UTC, so the database always stores UTC.
    @field_validator("booking_cutoff", "pickup_start", "pickup_end")
    @classmethod
    def to_utc(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    # Checks the order of the times and the size limits.
    @model_validator(mode="after")
    def check_schedule_and_size(self) -> "CampusDropCreate":
        if not self.booking_cutoff < self.pickup_start:
            raise ValueError("booking_cutoff must be before pickup_start")
        if not self.pickup_start < self.pickup_end:
            raise ValueError("pickup_start must be before pickup_end")
        if self.capacity < self.target_participants:
            raise ValueError("capacity must be greater than or equal to target_participants")
        if self.capacity > settings.CAMPUS_DROP_MAX_CAPACITY:
            raise ValueError(f"capacity must not exceed {settings.CAMPUS_DROP_MAX_CAPACITY} in this prototype")
        return self


# What an operator sends to cancel a drop: a clear operational reason (low demand is never a reason).
class CampusDropCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=300)

    # Trims the reason and refuses a blank one.
    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = _clean_text(value)
        if len(cleaned) < 10:
            raise ValueError("reason must be at least 10 characters")
        return cleaned


# The pickup point shown inside a drop.
class DropPickupPoint(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    latitude: float
    longitude: float


# A Campus Drop as students see it. Counts are calculated by the backend from real participation rows.
# No participant names, emails or ids are ever included.
class CampusDropResponse(BaseModel):
    id: uuid.UUID
    title: str
    restaurant_id: str
    restaurant_name: str
    restaurant_source: RestaurantSource
    pickup_point: DropPickupPoint
    # Times in UTC (stored form)...
    booking_cutoff: datetime
    pickup_start: datetime
    pickup_end: datetime
    # ...and the same times in the campus time zone, for display.
    timezone: str
    booking_cutoff_local: datetime
    pickup_start_local: datetime
    pickup_end_local: datetime
    participant_count: int
    target_participants: int
    target_reached: bool
    capacity: int
    remaining_capacity: int
    status: DropStatus
    status_message: str
    booking_open: bool
    is_joined_by_me: bool
    can_join: bool
    cancellation_reason: str | None
    locked_at: datetime | None
    estimated_delivery_fee_paise: int
    # Number of confirmed baskets that received a simulated bill at finalization (None until finalized).
    finalized_basket_count: int | None
    is_simulated: bool = True
    simulation_notice: str = SIMULATION_NOTICE
    target_note: str = TARGET_NOTE
    delivery_fee_note: str = DELIVERY_FEE_NOTE


# Answer to join, leave, finalize and cancel: the drop plus a short message about what happened.
class CampusDropActionResponse(CampusDropResponse):
    message: str


# One page of the campus's drops.
class CampusDropListResponse(BaseModel):
    items: list[CampusDropResponse]
    total: int
    limit: int
    offset: int


# The drops the student has currently joined.
class CampusDropMineResponse(BaseModel):
    items: list[CampusDropResponse]
    count: int
