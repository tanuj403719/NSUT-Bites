"""Read-only live proof for the Swiggy Food MCP server.

Run from the backend folder:
    uv run python -m app.scripts.test_swiggy_live --latitude <lat> --longitude <lon> --query biryani

What it does: starts the official Swiggy login (you finish it in your own browser), lists the MCP
tools, then makes ONE read-only search_restaurants call and prints a short, sanitized summary.
It never calls cart, order or payment tools, and never prints tokens, codes or personal data.
"""

import argparse
import asyncio
import sys
from typing import Any

from app.core.config import settings
from app.exceptions.swiggy_exceptions import SwiggyAuthRequiredError, SwiggyError
from app.integrations.swiggy.client import SwiggyMcpClient
from app.integrations.swiggy.oauth import DEFAULT_CALLBACK_PORT, LocalAuthorizationSession

# Long enough for you to finish the browser login (phone number + OTP on Swiggy's own page).
LIVE_TIMEOUT_SECONDS = 300.0


# Reads the search settings from the command line, asking you if the coordinates are missing.
def read_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only Swiggy MCP live check")
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument("--query", default="biryani")
    parser.add_argument("--port", type=int, default=DEFAULT_CALLBACK_PORT)
    args = parser.parse_args()
    if args.latitude is None:
        args.latitude = float(input("Search latitude (e.g. from Google Maps): "))
    if args.longitude is None:
        args.longitude = float(input("Search longitude: "))
    if not (-90 <= args.latitude <= 90 and -180 <= args.longitude <= 180):
        sys.exit("Coordinates are out of range.")
    return args


# Prints the official Swiggy login URL and tells the developer what to do.
def show_login_url(url: str) -> None:
    print("\n=== ACTION NEEDED ===")
    print("1. Open this official Swiggy link in your browser:\n")
    print(url)
    print("\n2. If Swiggy asks for your phone number / OTP, enter them ONLY on Swiggy's page.")
    print("3. After you approve, the browser returns to http://localhost and shows 'Swiggy login received'.")
    print("Waiting for you...\n", flush=True)


# Describes a value's type without showing personal data.
def describe(value: Any) -> str:
    return type(value).__name__


# Prints a small, safe summary of the search result (names, cuisines, rating, status only).
def summarize(payload: dict[str, Any]) -> None:
    data = payload.get("data", payload)
    print("Top-level keys:", sorted(payload.keys()))
    print("Wrapped in 'data':", "data" in payload)
    restaurants = data.get("restaurants") if isinstance(data, dict) else None
    if not isinstance(restaurants, list):
        print("No 'restaurants' list found in the result.")
        return
    print(f"Restaurants returned: {len(restaurants)}")
    if restaurants and isinstance(restaurants[0], dict):
        first = restaurants[0]
        print("Fields of the first restaurant:", {k: describe(v) for k, v in sorted(first.items())})
    for entry in restaurants[:3]:
        if isinstance(entry, dict):
            print(
                " -",
                entry.get("name"),
                "| cuisines:", entry.get("cuisines"),
                "| rating:", entry.get("avgRating"),
                "| status:", entry.get("availabilityStatus"),
            )
    dishes = data.get("dishes") if isinstance(data, dict) else None
    if isinstance(dishes, list) and dishes and isinstance(dishes[0], dict) and "price" in dishes[0]:
        print("Sample dish price value as sent by Swiggy:", dishes[0].get("price"),
              "(unit NOT confirmed by the docs, so it is not converted)")


# Runs the whole read-only proof and returns a process exit code.
async def run(args: argparse.Namespace) -> int:
    session = LocalAuthorizationSession(port=args.port, ttl_seconds=LIVE_TIMEOUT_SECONDS, show_url=show_login_url)
    provider = session.build_provider(settings.SWIGGY_MCP_URL)
    try:
        async with SwiggyMcpClient(settings.SWIGGY_MCP_URL, LIVE_TIMEOUT_SECONDS, auth=provider) as client:
            print("Authorization: SUCCESS (authorized MCP session is open)")
            tools = await client.list_tools()
            print(f"MCP tools offered to this account ({len(tools)}):", tools)
            if "search_restaurants" not in tools:
                print("RESULT: search_restaurants is NOT available for this account.")
                return 2
            payload = await client.call_tool(
                "search_restaurants",
                {"query": args.query, "latitude": args.latitude, "longitude": args.longitude},
            )
            print("Live search_restaurants call: SUCCESS")
            summarize(payload)
            return 0
    except SwiggyAuthRequiredError as error:
        print(f"RESULT: authorization BLOCKED - {error}")
        print("Stop here. If Swiggy rejected the redirect/registration, approval from Swiggy is needed (see work_done.md).")
        return 1
    except SwiggyError as error:
        print(f"RESULT: live call FAILED - {type(error).__name__}: {error}")
        return 1
    finally:
        await session.close()  # stops the callback server and wipes the in-memory tokens


if __name__ == "__main__":
    sys.exit(asyncio.run(run(read_arguments())))
