"""Adds the predefined NSUT pickup points (and, only if asked, labelled demo Campus Drops with fictional demo
menus) to the existing campus.

Safe to run many times:
- existing rows are never changed, reactivated or deleted;
- a pickup point is added only if the campus has none with the same name (ignoring case and spaces);
- a demo drop is added only if the same demo drop does not already exist;
- a demo menu dish is added only to an OPEN demo drop (before its cutoff) that has no dish with that name.

The pickup points are PROPOSED prototype locations. They are not approved by NSUT or by Swiggy as delivery
locations. Their coordinates are one rounded, approximate campus-area placeholder shared by all three points;
they are NOT verified and NOT the exact position of each point.

No students, participants, baskets or demand are created. Demo drop restaurants, dishes and prices are
fictional (data_source 'demo'); they are not Swiggy prices and nothing here orders or pays for anything.

Run from the backend folder:
    uv run python -m app.scripts.seed_campus_drops                     # pickup points only
    uv run python -m app.scripts.seed_campus_drops --with-demo-drops   # pickup points + 3 demo drops + demo menus
"""

import argparse
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.campus import Campus
from app.models.campus_drop import CampusDrop
from app.models.campus_drop_menu_item import CampusDropMenuItem
from app.models.campus_pickup_point import CampusPickupPoint
from app.utils.text import normalize_name

# One approximate, UNVERIFIED campus-area coordinate (3 decimals, roughly 100 m), used for every predefined point
# because confirmed coordinates for the individual points are not available yet.
APPROX_CAMPUS_LATITUDE = Decimal("28.609")
APPROX_CAMPUS_LONGITUDE = Decimal("77.035")

PROTOTYPE_NOTE = (
    "Proposed prototype pickup location for NSUT Bites. Not approved by NSUT or Swiggy for deliveries. "
    "Coordinates are an approximate, unverified campus-area placeholder shared by all predefined points, "
    "not this point's exact position."
)

# The predefined pickup points, in the order they are added.
PREDEFINED_POINT_NAMES = (
    "Main Gate Pickup",
    "Hostel Common Pickup",
    "Academic Block Common Pickup",
)


# One demo drop to add (times are local campus times, relative to "days_ahead" days from today).
@dataclass(frozen=True)
class DemoDrop:
    title: str
    point_name: str
    restaurant_id: str
    restaurant_name: str
    days_ahead: int
    cutoff: time
    pickup_start: time
    pickup_end: time
    target_participants: int
    capacity: int


# One fictional dish for the demo menus (price in paise: 8900 = Rs 89).
@dataclass(frozen=True)
class DemoDish:
    name: str
    price_paise: int
    is_veg: bool


DEMO_DISH_NOTE = "DEMO dish with a fictional price, for the Campus Drop simulation only. Not a Swiggy price."
DEMO_MENU = [
    DemoDish("Paneer Roll", 8900, True),
    DemoDish("Veg Biryani", 12900, True),
    DemoDish("Chole Bhature", 9900, True),
    DemoDish("Veg Momos", 7900, True),
]

DEMO_DROPS = [
    DemoDrop("Lunch Campus Drop (Demo)", "Main Gate Pickup", "demo-kitchen-1", "Demo Kitchen (fictional)",
             1, time(12, 30), time(13, 0), time(13, 30), 10, 15),
    DemoDrop("Dinner Campus Drop (Demo)", "Hostel Common Pickup", "demo-rolls-1", "Demo Rolls Corner (fictional)",
             1, time(19, 30), time(20, 0), time(20, 30), 5, 10),
    DemoDrop("Lunch Campus Drop (Demo)", "Academic Block Common Pickup", "demo-kitchen-1", "Demo Kitchen (fictional)",
             2, time(12, 30), time(13, 0), time(13, 30), 10, 15),
]


# What the pickup point step did, so the caller can report it.
@dataclass
class PointSeedResult:
    points: dict[str, CampusPickupPoint]
    added: list[str]
    already_present: list[str]
    inactive: list[str]


# Turns a local campus date and time into a UTC timestamp.
def _utc(day: date, at: time, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, at, tzinfo=zone).astimezone(timezone.utc)


# Adds the predefined pickup points that are missing (active by default). A point that already exists with the
# same normalized name is reused exactly as it is: never updated, renamed or reactivated.
def _ensure_points(db: Session, campus: Campus) -> PointSeedResult:
    result = PointSeedResult(points={}, added=[], already_present=[], inactive=[])
    for name in PREDEFINED_POINT_NAMES:
        normalized = normalize_name(name)
        point = db.scalar(select(CampusPickupPoint).where(
            CampusPickupPoint.campus_id == campus.id, CampusPickupPoint.normalized_name == normalized))
        if point is None:
            point = CampusPickupPoint(
                campus_id=campus.id, name=name, normalized_name=normalized, description=PROTOTYPE_NOTE,
                latitude=APPROX_CAMPUS_LATITUDE, longitude=APPROX_CAMPUS_LONGITUDE, is_active=True,
            )
            db.add(point)
            db.flush()
            result.added.append(name)
        else:
            result.already_present.append(name)
            if not point.is_active:
                result.inactive.append(point.name)
        result.points[name] = point
    return result


# Adds the demo drops that do not exist yet (drops at inactive pickup points are skipped). Returns how many
# were added and every matching demo drop (new or already there), so their menus can be checked.
def _ensure_drops(
    db: Session, campus: Campus, points: dict[str, CampusPickupPoint], now: datetime
) -> tuple[int, list[CampusDrop]]:
    zone = ZoneInfo(campus.timezone)
    today = now.astimezone(zone).date()
    added = 0
    demo_drops: list[CampusDrop] = []
    for demo in DEMO_DROPS:
        point = points[demo.point_name]
        day = today + timedelta(days=demo.days_ahead)
        pickup_start, pickup_end = _utc(day, demo.pickup_start, zone), _utc(day, demo.pickup_end, zone)
        already_there = db.scalar(select(CampusDrop).where(
            CampusDrop.restaurant_id == demo.restaurant_id, CampusDrop.pickup_point_id == point.id,
            CampusDrop.pickup_start == pickup_start, CampusDrop.pickup_end == pickup_end,
        ).limit(1))
        if already_there is not None:
            if already_there.restaurant_source == "demo":  # only demo drops ever get a demo menu
                demo_drops.append(already_there)
            continue
        if not point.is_active:
            continue
        drop = CampusDrop(
            campus_id=campus.id, pickup_point_id=point.id, restaurant_id=demo.restaurant_id,
            restaurant_name=demo.restaurant_name, restaurant_source="demo", title=demo.title,
            booking_cutoff=_utc(day, demo.cutoff, zone), pickup_start=pickup_start, pickup_end=pickup_end,
            target_participants=demo.target_participants, capacity=demo.capacity, status="open", created_by=None,
        )
        db.add(drop)
        db.flush()
        demo_drops.append(drop)
        added += 1
    return added, demo_drops


# Adds the fictional demo dishes that are missing from each OPEN demo drop whose cutoff has not passed
# (existing dishes are never changed). Returns how many dishes were added.
def _ensure_demo_menus(db: Session, drops: list[CampusDrop], now: datetime) -> int:
    added = 0
    for drop in drops:
        if drop.status != "open" or drop.booking_cutoff <= now:
            continue
        existing = set(db.scalars(select(CampusDropMenuItem.name).where(CampusDropMenuItem.campus_drop_id == drop.id)))
        for dish in DEMO_MENU:
            if dish.name in existing:
                continue
            db.add(CampusDropMenuItem(
                campus_drop_id=drop.id, name=dish.name, description=DEMO_DISH_NOTE, price_paise=dish.price_paise,
                is_veg=dish.is_veg, is_available=True, data_source="demo",
            ))
            added += 1
    db.flush()
    return added


# Adds the predefined pickup points (and the demo drops with their demo menus only when include_demo_drops is
# True) to one campus
# inside the given session; the caller commits. Returns a short summary.
def seed_campus_drops(
    db: Session, campus_slug: str = "nsut", now: datetime | None = None, include_demo_drops: bool = False
) -> str:
    campus = db.scalar(select(Campus).where(Campus.slug == campus_slug))
    if campus is None:
        return f"Campus '{campus_slug}' not found. Run app.scripts.seed_campus first. Nothing changed."
    seeded = _ensure_points(db, campus)
    summary = (f"Pickup points added: {len(seeded.added)}. "
               f"Already present (left unchanged): {len(seeded.already_present)}.")
    if seeded.inactive:
        summary += f" Inactive and left inactive: {', '.join(seeded.inactive)}."
    if include_demo_drops:
        moment = now or datetime.now(timezone.utc)
        drops_added, demo_drops = _ensure_drops(db, campus, seeded.points, moment)
        dishes_added = _ensure_demo_menus(db, demo_drops, moment)
        summary += f" Demo Campus Drops added: {drops_added}. Demo menu dishes added: {dishes_added}."
    return summary + " Existing rows unchanged."


# Reads the command-line options.
def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Add the predefined NSUT pickup points (idempotent).")
    parser.add_argument("--campus-slug", default="nsut", help="Campus to add the points to (default: nsut).")
    parser.add_argument("--with-demo-drops", action="store_true",
                        help="Also add 3 clearly labelled demo Campus Drops with fictional restaurants and menus.")
    return parser.parse_args(argv)


# Runs the seed against the local database and saves it.
def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    with SessionLocal() as db:
        summary = seed_campus_drops(db, args.campus_slug, include_demo_drops=args.with_demo_drops)
        db.commit()
    print(summary)


if __name__ == "__main__":
    main()
