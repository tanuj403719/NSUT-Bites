from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# Where the data came from. "mock" is fictional test data and is never shown as live data.
DataSource = Literal["swiggy_live", "mock"]

# A search text: outer spaces are removed and it must not be empty.
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# Query parameters for searching restaurants. Location is sent by the client explicitly.
class SearchRestaurantsRequest(BaseModel):
    query: SearchText
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    offset: int = Field(default=0, ge=0)


# One restaurant. Fields Swiggy did not send stay None; nothing is made up.
class RestaurantResponse(BaseModel):
    restaurant_id: str | None = None  # Swiggy's own restaurant id, kept unchanged
    name: str
    cuisines: list[str] = []
    image_url: str | None = None
    availability_status: str | None = None  # e.g. OPEN / CLOSED / UNAVAILABLE as given by Swiggy
    rating: float | None = None
    total_ratings: int | None = None
    area_name: str | None = None
    distance_km: float | None = None
    delivery_time_minutes: int | None = None


# One dish. Price is a menu price only, not a checkout total.
class MenuItemResponse(BaseModel):
    menu_item_id: str | None = None  # Swiggy's own dish id, kept unchanged
    name: str
    description: str | None = None
    # Price exactly as Swiggy sends it. The docs do not say the unit (rupees or paise),
    # so we do not convert it. It is not a guaranteed checkout total.
    price: float | None = None
    is_veg: bool | None = None
    in_stock: bool | None = None
    rating: float | None = None
    image_url: str | None = None
    is_bestseller: bool | None = None
    has_variants: bool | None = None
    has_addons: bool | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None


# Result of a restaurant search, with paging info.
class RestaurantSearchResponse(BaseModel):
    data_source: DataSource
    query: str
    restaurants: list[RestaurantResponse]
    total_restaurants: int | None = None
    has_more: bool | None = None
    next_offset: int | None = None


# A menu section (like "Biryani"). Some sections contain sub-sections.
# Swiggy's live menu sends at most 10 dishes per section; total_items / has_more_items say when a section
# has more dishes than were sent (the tool offers no way to fetch the rest), so clients can say so honestly.
class MenuCategoryResponse(BaseModel):
    category_id: str | None = None
    title: str
    items: list[MenuItemResponse] = []
    subcategories: list["MenuCategoryResponse"] = []
    total_items: int | None = None
    has_more_items: bool | None = None


# A restaurant together with one page of its menu (paging is over categories).
class RestaurantMenuResponse(BaseModel):
    data_source: DataSource
    restaurant: RestaurantResponse
    categories: list[MenuCategoryResponse]
    page: int | None = None
    page_size: int | None = None
    total_categories: int | None = None
    has_more: bool | None = None


# Result of searching dishes across restaurants.
class MenuSearchResponse(BaseModel):
    data_source: DataSource
    query: str
    items: list[MenuItemResponse]
    total_items: int | None = None
    has_more: bool | None = None
    next_offset: int | None = None
