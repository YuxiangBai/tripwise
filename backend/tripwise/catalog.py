"""Small, offline Midtown catalog. All transportation figures are demo estimates."""

import json
from datetime import date
from itertools import permutations
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path

from tripwise.feasibility import TravelTable
from tripwise.models import Place, TravelOption

CATALOG = Path(__file__).with_name("midtown.json")


def _minute(clock: str) -> int:
    hour, minute = map(int, clock.split(":"))
    return hour * 60 + minute


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance between approximate coordinates (Haversine)."""
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def _options(km: float) -> list[TravelOption]:
    # Approximate street detours, a 5 km/h walk and a five-minute taxi pickup.
    street_km = 1.3 * km
    options = [TravelOption("walk", ceil(street_km * 60 / 5))]
    if street_km >= 0.5:
        options.append(TravelOption("taxi", 5 + ceil(street_km * 4),
                                    700 + round(street_km * 250)))
    if street_km >= 1:
        # Synthetic ride with eight minutes for station access and four for waiting.
        options.append(TravelOption("subway", 12 + ceil(km * 2), 300, access_walk_minutes=8))
    return options


def load_midtown(on: date, *, data: dict | None = None) -> tuple[str, dict[str, Place], TravelTable]:
    """Return the origin ID, open places by ID and the day's directed travel table.

    Hours are regular Monday–Sunday intervals. No holidays or real-time closures.
    """
    if data is None:
        data = json.loads(CATALOG.read_text(encoding="utf-8"))
    start = data["origin"]
    coordinates = {start["id"]: (start["lat"], start["lon"])}
    places = {}
    for row in data["places"]:
        hours = row["hours"][on.weekday()]
        if hours is None:
            continue
        opens, closes = map(_minute, hours.split("-"))
        key = row["id"]
        if key in coordinates:
            raise ValueError(f"Duplicate location ID {key}")
        places[key] = Place(row["name"], row["minutes"], row["admission_cents"],
                            opens, closes, category=row["category"], place_id=key)
        coordinates[key] = (row["lat"], row["lon"])

    travel = {
        (a, b): _options(_distance_km(coordinates[a], coordinates[b]))
        for a, b in permutations(coordinates, 2)
    }
    return start["id"], places, travel
