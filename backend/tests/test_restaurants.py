import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.dependencies.restaurant import get_restaurant_service
from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyInvalidResponseError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy.adapter import SwiggyFoodAdapter
from app.integrations.swiggy.client import SwiggyMcpClient, translate_error
from app.main import app
from app.models import Campus
from app.schemas.restaurant_schema import SearchRestaurantsRequest
from app.services.restaurant_service import RestaurantService

PASSWORD = "correct-horse-battery-staple"
LOCATION = {"latitude": 28.6, "longitude": 77.0}  # test values only


# Registers and logs in a test user, and returns Authorization headers.
@pytest.fixture()
def auth_headers(client: TestClient, campus: Campus) -> dict[str, str]:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    client.post(
        "/api/v1/auth/register",
        json={"full_name": "T", "email": email, "password": PASSWORD, "campus_slug": campus.slug},
    )
    token = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# Forces mock mode for a test, whatever .env says.
@pytest.fixture()
def mock_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")


# A pretend MCP client: it records calls and returns a prepared answer (or raises a prepared error).
class FakeClient:
    # Creates the fake with the payload to return and an optional error to raise.
    def __init__(self, payload: dict | None = None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[tuple[str, dict]] = []

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        return None

    # Records the call, then returns the payload or raises the error.
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict:
        self.calls.append((name, arguments))
        if self.error:
            raise self.error
        return self.payload or {}


# Builds a service whose live adapter uses the given fake client.
def live_service(fake: FakeClient) -> RestaurantService:
    return RestaurantService(SwiggyFoodAdapter(lambda: fake))  # type: ignore[arg-type]


# Makes the whole app use a service that talks to the given fake client.
def use_fake(fake: FakeClient) -> None:
    app.dependency_overrides[get_restaurant_service] = lambda: live_service(fake)


# ---------- Authentication ----------


# All three endpoints need a login token.
@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/restaurants/search?query=a&latitude=1&longitude=1",
        "/api/v1/restaurants/r1/menu?latitude=1&longitude=1",
        "/api/v1/menu/search?query=a&latitude=1&longitude=1",
    ],
)
def test_authentication_required(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 401


# ---------- Mock mode ----------


# Restaurant search works in mock mode and says the data is mock.
def test_search_restaurants_mock(client, auth_headers, mock_mode) -> None:
    response = client.get("/api/v1/restaurants/search", params={"query": "biryani", **LOCATION}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "mock"
    assert [r["name"] for r in body["restaurants"]] == ["Mock Biryani House"]


# A restaurant menu can be fetched, and mock ids are clearly fake.
def test_restaurant_menu_mock(client, auth_headers, mock_mode) -> None:
    response = client.get("/api/v1/restaurants/mock-rest-1/menu", params=LOCATION, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "mock"
    assert body["restaurant"]["restaurant_id"] == "mock-rest-1"
    assert len(body["categories"][0]["items"]) == 2


# Dish search works, including the veg filter.
def test_menu_search_mock(client, auth_headers, mock_mode) -> None:
    params = {"query": "biryani", **LOCATION}
    response = client.get("/api/v1/menu/search", params=params, headers=auth_headers)
    assert response.status_code == 200 and response.json()["data_source"] == "mock"
    assert len(response.json()["items"]) == 2
    veg = client.get("/api/v1/menu/search", params={**params, "veg_only": True}, headers=auth_headers)
    assert [i["name"] for i in veg.json()["items"]] == ["Mock Veg Biryani"]


# ---------- Input validation ----------


# Coordinates outside the valid range or missing are rejected with 422.
@pytest.mark.parametrize(
    "location",
    [{"latitude": 91, "longitude": 0}, {"latitude": 0, "longitude": 181}, {"latitude": -91, "longitude": 0}, {}],
)
def test_invalid_coordinates(client, auth_headers, mock_mode, location) -> None:
    response = client.get("/api/v1/restaurants/search", params={"query": "a", **location}, headers=auth_headers)
    assert response.status_code == 422
    response = client.get("/api/v1/restaurants/r1/menu", params=location, headers=auth_headers)
    assert response.status_code == 422


# Empty or blank search text is rejected.
@pytest.mark.parametrize("query", ["", "   "])
def test_empty_query(client, auth_headers, mock_mode, query) -> None:
    for url in ("/api/v1/restaurants/search", "/api/v1/menu/search"):
        response = client.get(url, params={"query": query, **LOCATION}, headers=auth_headers)
        assert response.status_code == 422


# ---------- Live adapter behaviour (with a fake MCP client) ----------


# Live answers are labelled swiggy_live, real ids are kept and arguments follow the Swiggy docs.
def test_live_search_maps_fields_and_arguments(client, auth_headers) -> None:
    fake = FakeClient({"data": {
        "restaurants": [{"id": "123", "name": "Real Place", "cuisines": ["Thali"], "avgRating": 4.5,
                         "availabilityStatus": "OPEN", "deliveryTimeMinutes": 30}],
        "hasMore": True, "nextOffset": "10", "totalRestaurants": 40,
    }})
    use_fake(fake)
    response = client.get("/api/v1/restaurants/search", params={"query": "thali", **LOCATION, "offset": 0}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "swiggy_live"
    assert body["restaurants"][0]["restaurant_id"] == "123"
    assert body["restaurants"][0]["rating"] == 4.5
    assert (body["has_more"], body["next_offset"]) == (True, 10)
    assert fake.calls == [("search_restaurants", {"query": "thali", "latitude": 28.6, "longitude": 77.0, "offset": 0})]


# Menu and dish tools are called with the documented argument names.
def test_live_menu_and_dish_arguments(client, auth_headers) -> None:
    fake = FakeClient({"data": {"restaurant": {"id": "9", "name": "R", "isOpen": True},
                                "categories": [{"title": "Main", "items": [{"id": "i1", "name": "Dish", "price": 120}]}],
                                "page": 1, "pageSize": 5, "totalCategories": 1, "hasMore": False}})
    use_fake(fake)
    menu = client.get("/api/v1/restaurants/9/menu", params={**LOCATION, "page": 1, "page_size": 5}, headers=auth_headers)
    assert menu.status_code == 200
    assert menu.json()["restaurant"]["availability_status"] == "OPEN"
    assert menu.json()["categories"][0]["items"][0]["menu_item_id"] == "i1"
    assert fake.calls[0] == ("get_restaurant_menu", {"restaurantId": "9", "latitude": 28.6, "longitude": 77.0, "page": 1, "pageSize": 5})

    fake2 = FakeClient({"data": {"items": [{"menu_item_id": "m1", "name": "Dosa", "price": 90, "inStock": 1,
                                            "restaurant_id": "9", "restaurant_name": "R"}], "totalItems": 1, "hasMore": False}})
    use_fake(fake2)
    dishes = client.get("/api/v1/menu/search", params={"query": "dosa", **LOCATION, "veg_only": True}, headers=auth_headers)
    assert dishes.status_code == 200 and dishes.json()["items"][0]["in_stock"] is True
    assert fake2.calls[0][0] == "search_menu" and fake2.calls[0][1]["vegFilter"] == 1


# Missing optional fields stay null; nothing is invented.
def test_missing_optional_fields(client, auth_headers) -> None:
    use_fake(FakeClient({"data": {"restaurants": [{"name": "Bare Minimum"}]}}))
    response = client.get("/api/v1/restaurants/search", params={"query": "x", **LOCATION}, headers=auth_headers)
    restaurant = response.json()["restaurants"][0]
    assert restaurant["name"] == "Bare Minimum"
    for field in ("restaurant_id", "rating", "image_url", "availability_status", "distance_km"):
        assert restaurant[field] is None
    assert restaurant["cuisines"] == []


# ---------- Errors ----------


# Provider problems become safe HTTP errors with short messages.
@pytest.mark.parametrize(
    "error, status_code",
    [
        (SwiggyUnavailableError("secret-detail"), 502),
        (SwiggyToolError("secret-detail"), 502),
        (SwiggyInvalidResponseError("secret-detail"), 502),
        (SwiggyTimeoutError("secret-detail"), 504),
        (SwiggyAuthRequiredError("secret-detail"), 503),
        (SwiggyToolNotAllowedError("secret-detail"), 500),
    ],
)
def test_provider_errors_handled(client, auth_headers, error, status_code) -> None:
    use_fake(FakeClient(error=error))
    response = client.get("/api/v1/restaurants/search", params={"query": "x", **LOCATION}, headers=auth_headers)
    assert response.status_code == status_code
    assert "secret-detail" not in response.text


# Wrongly shaped provider data is rejected instead of passed on.
@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"restaurants": "not-a-list"}},
        {"data": {"restaurants": [{"cuisines": ["x"]}]}},  # no name
        {"data": {"restaurants": ["just-a-string"]}},
        {"data": "nope"},
    ],
)
def test_invalid_mcp_payload_rejected(client, auth_headers, payload) -> None:
    use_fake(FakeClient(payload))
    response = client.get("/api/v1/restaurants/search", params={"query": "x", **LOCATION}, headers=auth_headers)
    assert response.status_code == 502


# Live mode never answers with mock data: without a connected Swiggy account the student gets a clear error.
def test_live_mode_never_returns_mock(client, auth_headers, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "live")
    response = client.get("/api/v1/restaurants/search", params={"query": "biryani", **LOCATION}, headers=auth_headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "SWIGGY_CONNECTION_REQUIRED"
    assert "mock" not in response.text.lower()


# In live mode the dependency builds the live adapter, not the mock one.
def test_live_mode_uses_live_adapter(monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "live")
    service = get_restaurant_service(SimpleNamespace(id=uuid.uuid4()))
    assert isinstance(service._adapter, SwiggyFoodAdapter)


# ---------- MCP client ----------


# Builds a client with a pretend session already attached.
def client_with_session(session: Any, timeout: float = 1.0) -> SwiggyMcpClient:
    mcp_client = SwiggyMcpClient("https://example.invalid/food", timeout_seconds=timeout)
    mcp_client._session = session
    return mcp_client


# A pretend session that offers the given tool names and answers with the given result.
def fake_session(result: Any, tools: tuple[str, ...] = ("search_restaurants",), delay: float = 0) -> SimpleNamespace:
    # Pretends to list tools.
    async def list_tools() -> SimpleNamespace:
        return SimpleNamespace(tools=[SimpleNamespace(name=n) for n in tools])

    # Pretends to run a tool, optionally slowly.
    async def call_tool(name: str, arguments: dict, **kwargs: Any) -> Any:
        await asyncio.sleep(delay)
        return result

    return SimpleNamespace(list_tools=list_tools, call_tool=call_tool)


# A slow Swiggy answer ends in our timeout error.
def test_client_timeout() -> None:
    session = fake_session(SimpleNamespace(isError=False, structuredContent={"data": {}}), delay=1)
    with pytest.raises(SwiggyTimeoutError):
        asyncio.run(client_with_session(session, timeout=0.05).call_tool("search_restaurants", {}))


# Only read-only discovery tools can be called; ordering tools are refused before any network call.
@pytest.mark.parametrize("tool", ["place_food_order", "update_food_cart", "confirm_order", "create_address"])
def test_client_blocks_non_discovery_tools(tool: str) -> None:
    session = fake_session(SimpleNamespace(isError=False, structuredContent={}), tools=(tool,))
    with pytest.raises(SwiggyToolNotAllowedError):
        asyncio.run(client_with_session(session).call_tool(tool, {}))


# A tool Swiggy does not list for this connection is not called.
def test_client_requires_tool_discovery() -> None:
    session = fake_session(SimpleNamespace(isError=False, structuredContent={}), tools=("search_menu",))
    with pytest.raises(SwiggyUnavailableError):
        asyncio.run(client_with_session(session).call_tool("search_restaurants", {}))


# Good, error and empty results are read correctly.
def test_client_reads_results() -> None:
    good = SimpleNamespace(isError=False, structuredContent={"data": {"restaurants": []}})
    assert asyncio.run(client_with_session(fake_session(good)).call_tool("search_restaurants", {})) == good.structuredContent

    flagged = SimpleNamespace(isError=True, structuredContent={"success": False, "error": {"message": "x"}})
    with pytest.raises(SwiggyToolError):
        asyncio.run(client_with_session(fake_session(flagged)).call_tool("search_restaurants", {}))

    soft_fail = SimpleNamespace(isError=False, structuredContent={"success": False})
    with pytest.raises(SwiggyToolError):
        asyncio.run(client_with_session(fake_session(soft_fail)).call_tool("search_restaurants", {}))

    empty = SimpleNamespace(isError=False, structuredContent=None, content=[SimpleNamespace(text="not json")])
    with pytest.raises(SwiggyInvalidResponseError):
        asyncio.run(client_with_session(fake_session(empty)).call_tool("search_restaurants", {}))


# Low-level errors are translated into our own errors.
def test_translate_error() -> None:
    assert isinstance(translate_error(TimeoutError()), SwiggyTimeoutError)
    assert isinstance(translate_error(ConnectionError()), SwiggyUnavailableError)
    assert isinstance(translate_error(ExceptionGroup("g", [TimeoutError()])), SwiggyTimeoutError)


# Reading the schema directly: the adapter keeps real ids and does not alter them.
def test_adapter_keeps_ids() -> None:
    fake = FakeClient({"data": {"restaurants": [{"id": "55501", "name": "Real"}]}})
    request = SearchRestaurantsRequest(query="a", latitude=1, longitude=1)
    result = asyncio.run(live_service(fake).search_restaurants(request))
    assert result.restaurants[0].restaurant_id == "55501"


# Regression test: if the SDK reports a failed HTTP call as a cancellation, the real 401
# (raised while closing) becomes SwiggyAuthRequiredError instead of leaking CancelledError.
def test_client_cancellation_becomes_auth_error() -> None:
    import httpx

    response = httpx.Response(401, request=httpx.Request("POST", "https://example.invalid"))
    real_cause = httpx.HTTPStatusError("401", request=response.request, response=response)

    # Pretends to be the connection stack whose close() reveals the real error.
    class FailingStack:
        # Raises the hidden real error, like the SDK does when closing.
        async def aclose(self) -> None:
            raise ExceptionGroup("transport", [real_cause])

    mcp_client = SwiggyMcpClient("https://example.invalid/food", timeout_seconds=1)
    mcp_client._exit_stack = FailingStack()  # type: ignore[assignment]
    error = asyncio.run(mcp_client._failure(asyncio.CancelledError()))
    assert isinstance(error, SwiggyAuthRequiredError)
