from decimal import Decimal

from app.exceptions.swiggy_exceptions import SwiggyOrderReferenceError
from app.integrations.swiggy.order_models import (
    ProviderOrderDetails,
    ProviderOrderItem,
    ProviderOrderPricing,
    ProviderOrderSummary,
)
from app.utils.money import rupees_to_paise
from app.schemas.restaurant_schema import (
    MenuCategoryResponse,
    MenuItemResponse,
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)

MOCK_SOURCE = "mock"

# Fictional restaurants for local development. These are NOT real Swiggy restaurants or ids.
MOCK_RESTAURANTS = [
    RestaurantResponse(
        restaurant_id="mock-rest-1",
        name="Mock Biryani House",
        cuisines=["Biryani", "North Indian"],
        availability_status="OPEN",
        rating=4.2,
        area_name="Mock Area",
    ),
    RestaurantResponse(
        restaurant_id="mock-rest-2",
        name="Mock Pizza Corner",
        cuisines=["Pizza", "Italian"],
        availability_status="CLOSED",
    ),
]

# Fictional dishes. Prices are made-up numbers for testing only.
MOCK_MENU_ITEMS = [
    MenuItemResponse(
        menu_item_id="mock-item-1", name="Mock Chicken Biryani", price=250.0, is_veg=False,
        in_stock=True, restaurant_id="mock-rest-1", restaurant_name="Mock Biryani House",
    ),
    MenuItemResponse(
        menu_item_id="mock-item-2", name="Mock Veg Biryani", price=200.0, is_veg=True,
        in_stock=True, restaurant_id="mock-rest-1", restaurant_name="Mock Biryani House",
    ),
    MenuItemResponse(
        menu_item_id="mock-item-3", name="Mock Margherita Pizza", price=300.0, is_veg=True,
        restaurant_id="mock-rest-2", restaurant_name="Mock Pizza Corner",
    ),
]



# Fictional previous orders (NOT anybody's real history). Statuses are made-up test words.
MOCK_ORDER_DETAILS = [
    # Delivered, with a coupon discount.
    ProviderOrderDetails(
        order_id="mock-order-1", provider_order_id="mock-order-1", restaurant_id="mock-rest-1", restaurant_name="Mock Biryani House",
        order_status="DELIVERED", post_status="DELIVERED", ordered_time="2026-01-05 13:10",
        items=[ProviderOrderItem(item_id="mock-item-1", name="Mock Chicken Biryani", quantity=2,
                                 base_price=250.0, final_price=500.0, packing_charges=10.0, is_veg=False)],
        pricing=ProviderOrderPricing(item_total=500.0, order_total=480.0, order_discount=50.0,
                                     coupon_discount=50.0, delivery_charge=20.0, tax=10.0, is_coupon_applied=True),
    ),
    # Cancelled.
    ProviderOrderDetails(
        order_id="mock-order-2", provider_order_id="mock-order-2", restaurant_id="mock-rest-2", restaurant_name="Mock Pizza Corner",
        order_status="CANCELLED", post_status="CANCELLED", ordered_time="2026-01-04 20:30",
        items=[ProviderOrderItem(item_id="mock-item-3", name="Mock Margherita Pizza", quantity=1,
                                 base_price=300.0, final_price=300.0, is_veg=True)],
        pricing=ProviderOrderPricing(item_total=300.0, order_total=0.0, order_discount=0.0,
                                     coupon_discount=0.0, delivery_charge=0.0, tax=0.0, is_coupon_applied=False),
    ),
    # Delivered, no discount.
    ProviderOrderDetails(
        order_id="mock-order-3", provider_order_id="mock-order-3", restaurant_id="mock-rest-1", restaurant_name="Mock Biryani House",
        order_status="DELIVERED", post_status="DELIVERED", ordered_time="2026-01-03 12:00",
        items=[ProviderOrderItem(item_id="mock-item-2", name="Mock Veg Biryani", quantity=1,
                                 base_price=200.0, final_price=200.0, is_veg=True)],
        pricing=ProviderOrderPricing(item_total=200.0, order_total=230.0, order_discount=0.0,
                                     coupon_discount=0.0, delivery_charge=20.0, tax=10.0, is_coupon_applied=False),
    ),
    # Still being prepared (active).
    ProviderOrderDetails(
        order_id="mock-order-4", provider_order_id="mock-order-4", restaurant_id="mock-rest-1", restaurant_name="Mock Biryani House",
        order_status="PREPARING", post_status="PREPARING", ordered_time="2026-01-06 19:45",
        items=[ProviderOrderItem(item_id="mock-item-1", name="Mock Chicken Biryani", quantity=1,
                                 base_price=250.0, final_price=250.0, is_veg=False)],
        pricing=ProviderOrderPricing(item_total=250.0, order_total=280.0, order_discount=0.0,
                                     coupon_discount=0.0, delivery_charge=20.0, tax=10.0, is_coupon_applied=False),
    ),
]




# Gives the fictional mock amounts exact paise values. Mock prices are defined by us in rupees, so this is
# safe here (real Swiggy amounts are converted only when Swiggy labels them with "₹").
def _add_mock_paise(orders: list[ProviderOrderDetails]) -> None:
    for order in orders:
        if order.pricing.order_total is not None:
            order.pricing.order_total_paise = rupees_to_paise(Decimal(str(order.pricing.order_total)))
        if order.pricing.order_discount is not None:
            order.pricing.discount_paise = rupees_to_paise(Decimal(str(order.pricing.order_discount)))
        for item in order.items:
            if item.final_price is not None:
                item.line_price_paise = rupees_to_paise(Decimal(str(item.final_price)))


_add_mock_paise(MOCK_ORDER_DETAILS)


# Offline stand-in for the live adapter. It returns the same response types, always labelled "mock".
class MockSwiggyAdapter:
    # Returns mock restaurants whose name or cuisine contains the search text.
    async def search_restaurants(self, request: SearchRestaurantsRequest) -> RestaurantSearchResponse:
        text = request.query.lower()
        matches = [
            r for r in MOCK_RESTAURANTS
            if text in r.name.lower() or any(text in c.lower() for c in r.cuisines)
        ]
        return RestaurantSearchResponse(
            data_source=MOCK_SOURCE,
            query=request.query,
            restaurants=matches,
            total_restaurants=len(matches),
            has_more=False,
        )

    # Returns a mock menu for a known mock restaurant; an unknown id gives an empty menu list.
    async def get_restaurant_menu(
        self, restaurant_id: str, latitude: float, longitude: float, page: int, page_size: int
    ) -> RestaurantMenuResponse:
        restaurant = next((r for r in MOCK_RESTAURANTS if r.restaurant_id == restaurant_id), None)
        if restaurant is None:
            restaurant = RestaurantResponse(restaurant_id=restaurant_id, name="Mock Restaurant")
            items: list[MenuItemResponse] = []
        else:
            items = [i for i in MOCK_MENU_ITEMS if i.restaurant_id == restaurant_id]
        categories = [MenuCategoryResponse(category_id="mock-cat-1", title="Mock Menu", items=items)]
        return RestaurantMenuResponse(
            data_source=MOCK_SOURCE,
            restaurant=restaurant,
            categories=categories if page == 1 else [],
            page=page,
            page_size=page_size,
            total_categories=1,
            has_more=False,
        )

    # Returns mock dishes whose name contains the search text, optionally only vegetarian ones.
    async def search_menu(
        self, request: SearchRestaurantsRequest, veg_only: bool | None
    ) -> MenuSearchResponse:
        text = request.query.lower()
        matches = [i for i in MOCK_MENU_ITEMS if text in i.name.lower()]
        if veg_only is not None:
            matches = [i for i in matches if i.is_veg is veg_only]
        return MenuSearchResponse(
            data_source=MOCK_SOURCE,
            query=request.query,
            items=matches,
            total_items=len(matches),
            has_more=False,
        )

    # Tells callers this adapter returns fictional data.
    data_source = MOCK_SOURCE

    # Returns the fictional orders (newest first), at most "limit" of them.
    async def get_order_history(self, limit: int) -> list[ProviderOrderSummary]:
        return [
            ProviderOrderSummary(
                order_id=order.order_id, restaurant_id=order.restaurant_id, restaurant_name=order.restaurant_name,
                order_status=order.order_status, order_delivery_status=order.post_status,
                ordered_time=order.ordered_time,
                ordered_items_text=", ".join(f"{item.quantity} x {item.name}" for item in order.items),
                order_total_raw=None if order.pricing.order_total is None else str(order.pricing.order_total),
                is_active=order.order_status == "PREPARING",
            )
            for order in MOCK_ORDER_DETAILS[:limit]
        ]

    # Returns the fictional details of one mock order.
    async def get_order_details(self, order_id: str) -> ProviderOrderDetails:
        for order in MOCK_ORDER_DETAILS:
            if order.order_id == order_id:
                return order
        raise SwiggyOrderReferenceError("Unknown mock order")

    # Returns the fictional details of several orders, in the same order as asked.
    async def get_many_order_details(self, order_ids: list[str]) -> list[ProviderOrderDetails]:
        return [await self.get_order_details(order_id) for order_id in order_ids]
