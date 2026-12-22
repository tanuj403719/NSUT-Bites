import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

Rating = Annotated[int, Field(strict=True, ge=1, le=5)]
ReviewText = Annotated[str, Field(min_length=1, max_length=500)]
FeedSort = Literal["latest", "price_low_to_high", "rating_high_to_low", "most_helpful", "trending"]
CampusFindStatus = Literal["pending", "published"]

HISTORICAL_PRICE_NOTE = (
    "Prices are historical: what this student paid in one past order (in paise, 100 paise = 1 rupee). "
    "They are not a current price or a guaranteed offer. item_price_paise is set only when a per-unit price "
    "was clear; discount_paise belongs to the whole order, never to the dish."
)
ATTRIBUTION = "Purchase checked with the student's own Swiggy order history. Powered by Swiggy."


# Trims a review and refuses one that is only spaces.
def _clean_review(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Review cannot be empty")
    return cleaned


# What a student sends to share a purchase. Prices, counts, campus, user and status are NOT accepted:
# any unexpected field is rejected, and the dish is resolved from Swiggy's verified order details.
class CampusFindCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_ref: str = Field(min_length=1, max_length=100)
    item_id: str | None = Field(default=None, min_length=1, max_length=100)
    dish_name: str | None = Field(default=None, min_length=1, max_length=200)
    rating: Rating
    review: ReviewText
    share_confirmed: StrictBool

    # Removes outer spaces from the review and rejects an empty one.
    @field_validator("review")
    @classmethod
    def clean_review(cls, value: str) -> str:
        return _clean_review(value) or ""

    # Requires explicit consent to share, and a dish chosen by item id or by name.
    @model_validator(mode="after")
    def check_consent_and_dish(self) -> "CampusFindCreate":
        if self.share_confirmed is not True:
            raise ValueError("share_confirmed must be true: you must agree to share this purchase with your campus")
        if not self.item_id and not (self.dish_name and self.dish_name.strip()):
            raise ValueError("Choose a dish: send item_id or dish_name")
        return self


# What an author may change: only the rating and the review text.
class CampusFindUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Rating | None = None
    review: ReviewText | None = None

    # Removes outer spaces from the review and rejects an empty one.
    @field_validator("review")
    @classmethod
    def clean_review(cls, value: str | None) -> str | None:
        return _clean_review(value)

    # Requires at least one of the two editable fields.
    @model_validator(mode="after")
    def require_change(self) -> "CampusFindUpdate":
        if self.rating is None and self.review is None:
            raise ValueError("Send rating and/or review to update")
        return self


# A Campus Find as other students may see it. No email, fingerprint, raw order id or private data.
class CampusFindResponse(BaseModel):
    id: uuid.UUID
    restaurant_id: str
    restaurant_name: str | None
    dish_name: str
    quantity: int | None
    is_veg: bool | None
    rating: int
    review: str
    status: CampusFindStatus
    verified_purchase: bool
    verified_purchase_count: int
    required_purchase_count: int
    repeat_purchase_verified: bool
    verification_method: str | None
    data_source: str
    item_price_paise: int | None
    order_total_paise: int | None
    discount_paise: int | None
    price_note: str = HISTORICAL_PRICE_NOTE
    attribution: str = ATTRIBUTION
    is_mine: bool
    # Counted by the backend from real vote records (never sent by the app). Always 0 for pending reviews.
    # Only the number is shown: who voted is never revealed.
    helpful_count: int = 0
    is_helpful_by_me: bool = False
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


# The author's own view: adds verification progress and a safe reason.
class CampusFindOwnerResponse(CampusFindResponse):
    verification_reason: str | None
    verification_message: str | None
    verified_at: datetime | None
    last_verification_at: datetime | None


# Answer to create and verify: the author's view plus a short message about what happened.
class CampusFindActionResponse(CampusFindOwnerResponse):
    message: str


# One page of the campus feed.
class CampusFindFeedResponse(BaseModel):
    items: list[CampusFindResponse]
    total: int
    limit: int
    offset: int
    sort: FeedSort


# The author's own reviews (pending and published).
class CampusFindMineResponse(BaseModel):
    items: list[CampusFindOwnerResponse]
    count: int
