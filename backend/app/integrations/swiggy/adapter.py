import logging
import re
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

from app.exceptions.swiggy_exceptions import SwiggyInvalidResponseError
from app.exceptions.swiggy_exceptions import SwiggyNoAddressError, SwiggyToolError
from app.integrations.swiggy import timing
from app.integrations.swiggy.client import PLAIN_TEXT_KEY, _mask_shape, _text_outline
from app.integrations.swiggy.order_models import (
    ProviderOrderDetails,
    ProviderOrderItem,
    ProviderOrderPricing,
    ProviderOrderSummary,
)
from app.utils.money import labelled_rupees_to_paise
from app.schemas.restaurant_schema import (
    MenuCategoryResponse,
    MenuItemResponse,
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)

LIVE_SOURCE = "swiggy_live"

logger = logging.getLogger("uvicorn.error")

# Status words accepted from the plain-text order details. A header piece is used as the status ONLY if it
# is one of these (or clearly says cancelled/failed/...), so a name is never mistaken for a status and no
# status is ever invented.
KNOWN_STATUS_WORDS = frozenset({
    "delivered", "cancelled", "canceled", "failed", "refunded", "rejected", "pending", "placed", "confirmed",
    "accepted", "preparing", "processing", "dispatched", "picked up", "out for delivery", "on the way",
    "arriving", "completed", "ordered",
})
BLOCKED_STATUS_HINTS = ("cancel", "fail", "refund", "reject", "void")
# Labels in the plain-text details whose money we keep. Address, payment and reorder lines are dropped.
TEXT_PRICE_LABELS = {
    "order total": "order_total", "item total": "item_total", "delivery fee": "delivery_charge",
    "delivery charge": "delivery_charge", "taxes": "tax", "tax": "tax", "discount": "order_discount",
}
_LABEL_LINE = re.compile(r"^(?P<label>[A-Za-z][A-Za-z ]{0,30}?)(?:\s*\(\d+\))?\s*:\s*(?P<value>.*)$")
# The explicit order header, e.g. "Order 123456 - Delivered (DELIVERED)": the id is the number right after "Order".
_ORDER_HEADER = re.compile(r"^order\s*(?:id|no\.?)?\s*[:#]?\s*(?P<id>\d+)(?=\s|$)", re.IGNORECASE)
_ITEM_LINE = re.compile(
    r"^[-•*]\s*(?P<name>.+?)\s+[x×]\s*(?P<qty>\d+)"
    r"(?:\s+-\s+(?P<price>₹?\s*\d[\d,]*(?:\.\d+)?))?"
    r"(?:\s*\|\s*(?P<label>[^\[|]+?))?\s*(?:\[[^\]]*\]?)?\s*$"
)


# Returns the value as text, or None if it is missing or not text/number. Never invents a value.
def _opt_str(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (str, int)):
        return str(value)
    return None


# Returns the value as a float, or None if it is missing or not a number.
def _opt_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


# Returns the value as an int (also accepts "10" or 10.0), or None if it is missing or not a number.
def _opt_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


# Returns a real bool, treating the numbers 1 and 0 as True and False; otherwise None.
def _opt_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return None


# Swiggy puts results inside "data". Returns that inner dictionary (or the payload itself if no "data").
def _unwrap(payload: dict[str, Any]) -> dict[str, Any]:
    inner = payload.get("data", payload)
    if not isinstance(inner, dict):
        raise SwiggyInvalidResponseError("Swiggy result has an unexpected shape")
    return inner


# Returns the list stored under a key, or an empty list when it is absent. A non-list is an invalid response.
def _list_field(data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise SwiggyInvalidResponseError(f"Swiggy field '{key}' is not a list")
    return value


# Makes sure a list entry is a dictionary that has a text "name".
def _require_named_dict(raw: Any, what: str) -> dict[str, Any]:
    if not isinstance(raw, dict) or not isinstance(raw.get("name"), str) or not raw["name"]:
        raise SwiggyInvalidResponseError(f"Swiggy {what} entry is missing a name")
    return raw


# Converts one Swiggy restaurant (from search or from a menu) into our RestaurantResponse.
# Menus send "deliveryTime" instead of "deliveryTimeMinutes"; live menus showed it in minutes next to
# Swiggy's own text like "15-20 MINS", so it is used only when deliveryTimeMinutes is absent.
def _to_restaurant(raw: Any) -> RestaurantResponse:
    raw = _require_named_dict(raw, "restaurant")
    cuisines = raw.get("cuisines")
    is_open = _opt_bool(raw.get("isOpen"))
    availability = _opt_str(raw.get("availabilityStatus"))
    if availability is None and is_open is not None:
        availability = "OPEN" if is_open else "CLOSED"
    delivery_minutes = _opt_int(raw.get("deliveryTimeMinutes"))
    if delivery_minutes is None:
        delivery_minutes = _opt_int(raw.get("deliveryTime"))
    return RestaurantResponse(
        restaurant_id=_opt_str(raw.get("id")),
        name=raw["name"],
        cuisines=[c for c in cuisines if isinstance(c, str)] if isinstance(cuisines, list) else [],
        image_url=_opt_str(raw.get("imageUrl")),
        availability_status=availability,
        rating=_opt_float(raw.get("avgRating")),
        total_ratings=_opt_int(raw.get("totalRatings")),
        area_name=_opt_str(raw.get("areaName")),
        distance_km=_opt_float(raw.get("distanceKm")),
        delivery_time_minutes=delivery_minutes,
    )


# Converts one Swiggy dish into our MenuItemResponse (search results and menus use slightly different names).
# The live menu sends a dish rating as text (for example "4.3"), so numeric text is read as a number.
def _to_menu_item(raw: Any) -> MenuItemResponse:
    raw = _require_named_dict(raw, "menu item")
    return MenuItemResponse(
        menu_item_id=_opt_str(raw.get("menu_item_id", raw.get("id"))),
        name=raw["name"],
        description=_opt_str(raw.get("description")),
        price=_opt_float(raw.get("price")),
        is_veg=_opt_bool(raw.get("isVeg")),
        in_stock=_opt_bool(raw.get("inStock")),
        rating=_num(raw.get("rating")),
        image_url=_opt_str(raw.get("imageUrl")),
        is_bestseller=_opt_bool(raw.get("isBestseller")),
        has_variants=_opt_bool(raw.get("hasVariants")),
        has_addons=_opt_bool(raw.get("hasAddons")),
        restaurant_id=_opt_str(raw.get("restaurant_id")),
        restaurant_name=_opt_str(raw.get("restaurant_name")),
    )


# Converts a Swiggy menu category (which may hold sub-categories) into MenuCategoryResponse.
# totalItems / hasMoreItems are kept so a client can tell the student when Swiggy sent only part of a section.
def _to_category(raw: Any) -> MenuCategoryResponse:
    if not isinstance(raw, dict) or not isinstance(raw.get("title"), str):
        raise SwiggyInvalidResponseError("Swiggy menu category is missing a title")
    return MenuCategoryResponse(
        category_id=_opt_str(raw.get("categoryId")),
        title=raw["title"],
        items=[_to_menu_item(item) for item in _list_field(raw, "items")],
        subcategories=[_to_category(sub) for sub in _list_field(raw, "subcategories")],
        total_items=_opt_int(raw.get("totalItems")),
        has_more_items=_opt_bool(raw.get("hasMoreItems")),
    )



# Returns a number from a number or a numeric string like "149" (money fields come as both). Else None.
def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


# Reads the "is_veg" text field (documented as a string): "1"/"true" -> True, "0"/"false" -> False, else None.
def _veg_from_text(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "veg"):
            return True
        if text in ("0", "false", "non-veg", "nonveg"):
            return False
    return None


# Picks an address id from a get_addresses answer. Only the id is kept; address text and phone are dropped.
def _pick_address_id(data: dict[str, Any]) -> str:
    resolution = data.get("resolution")
    if isinstance(resolution, dict) and _opt_str(resolution.get("defaultAddressId")):
        return str(_opt_str(resolution.get("defaultAddressId")))
    for address in _list_field(data, "addresses"):
        if isinstance(address, dict) and _opt_str(address.get("id")):
            return str(_opt_str(address.get("id")))
    raise SwiggyNoAddressError("No saved Swiggy address")


# Describes the STRUCTURE of a value (key names and type names only, no values) for safe debugging.
def _shape(value: Any, depth: int = 3) -> Any:
    if isinstance(value, dict):
        if depth == 0:
            return "dict"
        return {str(key): _shape(inner, depth - 1) for key, inner in list(value.items())[:40]}
    if isinstance(value, list):
        if not value or depth == 0:
            return f"list[{len(value)}]"
        return [f"list[{len(value)}] first item:", _shape(value[0], depth - 1)]
    return type(value).__name__


# Reads a money amount shown as text, like "₹1,249" or "349.50". Returns None if there is no number.
def _money_text(value: str) -> float | None:
    match = re.search(r"-?\d[\d,]*(?:\.\d+)?", value)
    return float(match.group().replace(",", "")) if match else None


# Says whether a header piece is a real order status (from our fixed list), not a name or an id.
def _looks_like_status(piece: str) -> bool:
    text = re.sub(r"[_\s]+", " ", piece.strip().lower())
    return text in KNOWN_STATUS_WORDS or any(hint in text for hint in BLOCKED_STATUS_HINTS)


# Finds status pieces in the unlabelled header lines, e.g. "... - Delivered (DELIVERED)" or "A | B".
def _statuses_from_header(header_lines: list[str]) -> list[str]:
    pieces: list[str] = []
    for line in header_lines:
        dash = re.match(r"^.*?\s+-\s+(?P<tail>[^()]+?)\s*(?:\((?P<code>[^)]*)\))?$", line)
        if dash:
            pieces += [dash.group("tail"), dash.group("code") or ""]
        pieces += line.split("|")
    found: list[str] = []
    for piece in (p.strip() for p in pieces):
        if piece and _looks_like_status(piece) and piece.lower() not in [f.lower() for f in found]:
            found.append(piece)
    return found


# Converts one item line like "- Paneer Roll x2 - ₹180 | Veg [image: ...]". The image link is dropped.
def _item_from_text(line: str) -> ProviderOrderItem:
    match = _ITEM_LINE.match(line)
    if match is None:  # keep only the visible name; never guess quantity or price
        name = re.sub(r"\[[^\]]*\]?", "", line.lstrip("-•* ")).strip()
        return ProviderOrderItem(name=name or "Unknown item")
    label = (match.group("label") or "").strip()
    price_text = match.group("price")
    return ProviderOrderItem(
        name=match.group("name").strip(),
        quantity=int(match.group("qty")),
        final_price=_money_text(price_text) if price_text else None,
        line_price_paise=labelled_rupees_to_paise(price_text),  # only when shown with "₹"
        is_veg=_veg_from_text(label) if label else None,
    )


# Reads the order id from the explicit header line ("Order <id> - ..."). Returns None if there is no such header.
# A number found anywhere else in the text is NOT accepted as the order's identity.
def _order_id_from_header(header_lines: list[str]) -> str | None:
    if not header_lines:
        return None
    match = _ORDER_HEADER.match(header_lines[0])
    return match.group("id") if match else None


# Builds order details from the plain labelled text Swiggy's live server actually returns.
# Keeps status, time, items and money; drops delivery address, payment method, reorder flag and images.
def _parse_order_text(text: str, order_id: str) -> ProviderOrderDetails:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header_lines: list[str] = []
    items: list[ProviderOrderItem] = []
    prices: dict[str, float | int | None] = {}
    ordered_time: str | None = None
    section: str | None = None
    seen_label = False
    for line in lines:
        label_match = _LABEL_LINE.match(line)
        if label_match and not line.startswith(("-", "•", "*")):
            seen_label = True
            label = label_match.group("label").strip().lower()
            value = label_match.group("value").strip()
            section = label
            if label == "placed":
                ordered_time = value or None
            elif label in TEXT_PRICE_LABELS:
                prices[TEXT_PRICE_LABELS[label]] = _money_text(value)
                if label == "order total":
                    prices["order_total_paise"] = labelled_rupees_to_paise(value)
                elif label == "discount":
                    prices["discount_paise"] = labelled_rupees_to_paise(value)
            continue  # delivery address, payment, reorderable and unknown labels are not kept
        if section == "items" and line.startswith(("-", "•", "*")):
            items.append(_item_from_text(line))
        elif not seen_label:
            header_lines.append(line)
    statuses = _statuses_from_header(header_lines)
    if not statuses and not items and "order_total" not in prices:
        raise SwiggyInvalidResponseError(f"Swiggy order details text has an unrecognised layout (outline: {_text_outline(text)})")
    if not statuses:
        # Not an error (we must not invent a status), but log the header LAYOUT so the parser can be fixed.
        logger.warning("Swiggy order status not recognised; header shapes: %s", [_mask_shape(line) for line in header_lines])
    return ProviderOrderDetails(
        order_id=order_id,
        provider_order_id=_order_id_from_header(header_lines),
        order_status=statuses[0] if statuses else None,
        post_status=statuses[1] if len(statuses) > 1 else None,
        ordered_time=ordered_time,
        items=items,
        pricing=ProviderOrderPricing(**prices),
    )


# Converts one entry of get_food_orders into our cleaned summary (private/unneeded fields are dropped).
def _to_order_summary(raw: Any) -> ProviderOrderSummary:
    if not isinstance(raw, dict) or _opt_str(raw.get("orderId")) is None:
        raise SwiggyInvalidResponseError("Swiggy order entry has no orderId")
    return ProviderOrderSummary(
        order_id=str(_opt_str(raw.get("orderId"))),
        restaurant_id=_opt_str(raw.get("restaurantId")),
        restaurant_name=_opt_str(raw.get("restaurantName")),
        order_status=_opt_str(raw.get("orderStatus")),
        order_delivery_status=_opt_str(raw.get("orderDeliveryStatus")),
        ordered_time=_opt_str(raw.get("orderedTime")),
        ordered_items_text=_opt_str(raw.get("orderedItems")),
        order_total_raw=_opt_str(raw.get("orderTotal")),
        is_active=_opt_bool(raw.get("isActiveOrder")),
    )


# Converts one purchased item from get_food_order_details (prices arrive as text; units are not converted).
def _to_order_item(raw: Any) -> ProviderOrderItem:
    raw = _require_named_dict(raw, "order item")
    quantity = _num(raw.get("quantity"))
    return ProviderOrderItem(
        item_id=_opt_str(raw.get("item_id")),
        external_item_id=_opt_str(raw.get("external_item_id")),
        name=raw["name"],
        quantity=int(quantity) if quantity is not None and quantity.is_integer() else None,
        base_price=_num(raw.get("base_price")),
        final_price=_num(raw.get("final_price")),
        packing_charges=_num(raw.get("packing_charges")),
        is_veg=_veg_from_text(raw.get("is_veg")),
    )


# Talks to the real Swiggy Food MCP server and turns its answers into our own response objects.
class SwiggyFoodAdapter:
    # Takes a function that gives MCP access for one request (as an async context manager). Live mode
    # passes the student's own authorized access: their reused session (Task 09A) or a one-request client.
    # Anything with "call_tool" works; the optional address-cache methods are used when present.
    def __init__(self, client_factory: Callable[[], AbstractAsyncContextManager[Any]]) -> None:
        self._client_factory = client_factory

    # Opens a connection, calls one read-only tool, and closes the connection again.
    async def _call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        async with self._client_factory() as client:
            return _unwrap(await client.call_tool(tool_name, arguments))

    # Finds restaurants with the "search_restaurants" tool.
    async def search_restaurants(self, request: SearchRestaurantsRequest) -> RestaurantSearchResponse:
        data = await self._call(
            "search_restaurants",
            {
                "query": request.query,
                "latitude": request.latitude,
                "longitude": request.longitude,
                "offset": request.offset,
            },
        )
        return RestaurantSearchResponse(
            data_source=LIVE_SOURCE,
            query=request.query,
            restaurants=[_to_restaurant(r) for r in _list_field(data, "restaurants")],
            total_restaurants=_opt_int(data.get("totalRestaurants")),
            has_more=_opt_bool(data.get("hasMore")),
            next_offset=_opt_int(data.get("nextOffset")),
        )

    # Returns the student's saved address id and whether it came from the short-lived cache.
    # The connection's cached id is used while fresh (Task 09A); otherwise get_addresses is asked and ONLY
    # the chosen id (Swiggy's own default first) is kept. Address text and phone numbers are thrown away here.
    @staticmethod
    async def _saved_address_id(client: Any, use_cache: bool = True) -> tuple[str, bool]:
        cached = client.cached_address_id() if use_cache and hasattr(client, "cached_address_id") else None
        if cached:
            timing.note("address_cache_hit")
            return cached, True
        address_id = _pick_address_id(_unwrap(await client.call_tool("get_addresses", {})))
        if hasattr(client, "remember_address_id"):
            client.remember_address_id(address_id)
        return address_id, False

    # Calls a tool that needs the student's address id. If Swiggy rejects a CACHED id (its error mentions
    # the address), the cached id is forgotten, the current address id is read again, and the call is tried once more.
    async def _call_with_address(
        self, client: Any, tool_name: str, arguments_for: Callable[[str], dict[str, Any]]
    ) -> dict[str, Any]:
        address_id, from_cache = await self._saved_address_id(client)
        try:
            return _unwrap(await client.call_tool(tool_name, arguments_for(address_id)))
        except SwiggyToolError as error:
            if not from_cache or "address" not in str(error).lower():
                raise
            client.forget_address_id()
            timing.note("cached_address_rejected")
            fresh_id, _ = await self._saved_address_id(client, use_cache=False)
            return _unwrap(await client.call_tool(tool_name, arguments_for(fresh_id)))

    # Gets one page of a restaurant's menu with the "get_restaurant_menu" tool.
    # The live tool REQUIRES "addressId" and does not accept latitude/longitude (confirmed from the tool's
    # published inputSchema and its "addressId is required" error), so the student's saved address id is
    # used (cached for a short while when possible). The coordinates are not sent to Swiggy.
    async def get_restaurant_menu(
        self, restaurant_id: str, latitude: float, longitude: float, page: int, page_size: int
    ) -> RestaurantMenuResponse:
        async with self._client_factory() as client:
            data = await self._call_with_address(
                client,
                "get_restaurant_menu",
                lambda address_id: {"restaurantId": restaurant_id, "addressId": address_id, "page": page, "pageSize": page_size},
            )
        return RestaurantMenuResponse(
            data_source=LIVE_SOURCE,
            restaurant=_to_restaurant(data.get("restaurant")),
            categories=[_to_category(c) for c in _list_field(data, "categories")],
            page=_opt_int(data.get("page")),
            page_size=_opt_int(data.get("pageSize")),
            total_categories=_opt_int(data.get("totalCategories")),
            has_more=_opt_bool(data.get("hasMore")),
        )

    # Searches dishes with the "search_menu" tool (vegFilter 1 = veg only).
    async def search_menu(
        self, request: SearchRestaurantsRequest, veg_only: bool | None
    ) -> MenuSearchResponse:
        arguments: dict[str, Any] = {
            "query": request.query,
            "latitude": request.latitude,
            "longitude": request.longitude,
            "offset": request.offset,
        }
        if veg_only is not None:
            arguments["vegFilter"] = 1 if veg_only else 0
        data = await self._call("search_menu", arguments)
        return MenuSearchResponse(
            data_source=LIVE_SOURCE,
            query=request.query,
            items=[_to_menu_item(i) for i in _list_field(data, "items")],
            total_items=_opt_int(data.get("totalItems")),
            has_more=_opt_bool(data.get("hasMore")),
            next_offset=_opt_int(data.get("nextOffset")),
        )

    # Tells callers this adapter returns real Swiggy data.
    data_source = LIVE_SOURCE

    # Gets the student's recent orders: uses the address id (cached for a short while when possible,
    # needed by Swiggy), then lists orders. Everything else about the addresses is discarded.
    async def get_order_history(self, limit: int) -> list[ProviderOrderSummary]:
        async with self._client_factory() as client:
            data = await self._call_with_address(
                client, "get_food_orders", lambda address_id: {"addressId": address_id, "orderCount": limit}
            )
        return [_to_order_summary(order) for order in _list_field(data, "orders")]

    # Gets one order's details (plain text or JSON) and keeps only safe fields (no address, phone, payment info).
    async def get_order_details(self, order_id: str) -> ProviderOrderDetails:
        async with self._client_factory() as client:
            raw = await client.call_tool("get_food_order_details", {"orderId": order_id})
        return self._details_from_raw(raw, order_id)

    # Gets several orders' details through ONE Swiggy session, one call at a time (never many in parallel).
    async def get_many_order_details(self, order_ids: list[str]) -> list[ProviderOrderDetails]:
        results: list[ProviderOrderDetails] = []
        async with self._client_factory() as client:
            for order_id in order_ids:
                raw = await client.call_tool("get_food_order_details", {"orderId": order_id})
                results.append(self._details_from_raw(raw, order_id))
        return results

    # Turns one raw get_food_order_details answer into cleaned details, from plain text or from JSON.
    def _details_from_raw(self, raw: dict[str, Any], order_id: str) -> ProviderOrderDetails:
        if isinstance(raw.get(PLAIN_TEXT_KEY), str):
            details = _parse_order_text(raw[PLAIN_TEXT_KEY], order_id)  # the format the live server really uses
        else:
            data = _unwrap(raw)  # the JSON format described in Swiggy's docs
            try:
                details = self._parse_order_details(data, order_id)
            except SwiggyInvalidResponseError as error:
                # Add the SHAPE (key names and types only, never values) so a developer can see what differs.
                raise SwiggyInvalidResponseError(f"{error}. Response shape: {_shape(data)}") from None
        # Safe log: true/false and counts only, never ids or values.
        logger.info(
            "Swiggy order details parsed: identity=%s, status_found=%s, items=%d, total_in_paise=%s",
            "confirmed" if details.identity_confirmed() else ("missing" if details.provider_order_id is None else "mismatched"),
            details.order_status is not None, len(details.items), details.pricing.order_total_paise is not None,
        )
        return details

    # Builds the cleaned order details from Swiggy's "get_food_order_details" answer.
    def _parse_order_details(self, data: dict[str, Any], order_id: str) -> ProviderOrderDetails:
        order = data.get("order")
        if not isinstance(order, dict):
            raise SwiggyInvalidResponseError("Swiggy order details are missing the order")
        return ProviderOrderDetails(
            order_id=order_id,
            provider_order_id=_opt_str(order.get("order_id")),  # the documented field; never filled in by us
            restaurant_id=_opt_str(order.get("restaurant_id")),
            restaurant_name=_opt_str(order.get("restaurant_name")),
            order_status=_opt_str(order.get("order_status")),
            post_status=_opt_str(order.get("post_status")),
            ordered_time=_opt_str(order.get("order_time")),
            items=[_to_order_item(item) for item in _list_field(order, "order_items")],
            pricing=ProviderOrderPricing(
                item_total=_num(order.get("item_total")),
                order_total=_num(order.get("order_total")),
                order_discount=_num(order.get("order_discount")),
                coupon_discount=_num(order.get("coupon_discount")),
                delivery_charge=_num(order.get("order_delivery_charge")),
                tax=_num(order.get("order_tax")),
                is_coupon_applied=_opt_bool(order.get("is_coupon_applied")),
            ),
        )
