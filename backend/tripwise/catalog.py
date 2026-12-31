"""Snapshot-backed NYC attraction data. All transportation figures are demo estimates."""

import json
from datetime import date
from itertools import permutations
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path
from typing import Protocol

from tripwise.feasibility import TravelTable
from tripwise.transport import options
from tripwise.subway import service_ids
from tripwise.subway_timetable import covered, scheduled_option
from tripwise.models import Place, TravelOption

CATALOG = Path(__file__).with_name("nyc.json")
MIDTOWN = Path(__file__).with_name("midtown.json")
DayData = tuple[str, dict[str, Place], TravelTable]


class AttractionProvider(Protocol):
    """One consistent version for display, generation and subsequent revisions."""

    def for_day(self, on: date) -> dict: ...
    def load(self, on: date) -> DayData: ...


def routing_zone(place):
    key = place["id"].removeprefix("start:")
    return {"city-island": "City Island", "rockaway": "Rockaway",
            "staten-island-ferry": "Manhattan"}.get(key, place.get("borough", "Manhattan"))


class LocalProvider:
    """Resolve a stored weekly schedule into the same daily data for UI and planner."""

    def __init__(self, data: dict, ferry: bool = False):
        self.booked_places = {}
        self.booked_durations = {}
        self.ferry = ferry
        self.data = data
        self.daily_origins = {}
        self.origin = data["origin"]
        self.starting_points = [self.origin, *data.get("starting_points", [])]
        seen = {p["id"] for p in self.starting_points}
        for row in data["places"]:
            if row["id"] in seen:
                raise ValueError(f"Duplicate location ID {row['id']}")
            seen.add(row["id"])
            if len(row["hours"]) != 7:
                raise ValueError(f"Expected seven weekdays for {row['id']}")
            if row["admission_cents"] is None and not row.get("browse_only"):
                raise ValueError(f"Missing price for {row['id']}")

        for row in sorted(data["places"], key=lambda p: p["name"].casefold()):
            self.starting_points.append({
                "id": "start:" + row["id"], "name": row["name"],
                "lat": row["lat"], "lon": row["lon"], "borough": row.get("borough", "Manhattan"),
            })

    def for_day(self, on: date) -> dict:
        weekday = on.weekday()
        rows = []
        origin = self.daily_origins.get(on, self.origin)
        starts_on_island = routing_zone(origin) == "Staten Island"
        for row in self.data["places"]:
            if self.data.get("routing_version") == 2 and row.get("browse_only") == "ferry":
                row = dict(row)
                local_visit = row["borough"] == "Staten Island" and row["id"] != "staten-island-ferry"
                if self.ferry or (starts_on_island and local_visit):
                    row.pop("browse_only")
                if row["id"] == "liberty-ellis":
                    row.update(hours=["09:00-16:30"]*7, hours_kind="window",
                               note="Five hours from The Battery including security, both islands and return. Confirm sailing times and tickets.")
                    if on.month == 12 and on.day == 25:
                        row["hours"] = [None]*7
            if starts_on_island and not self.ferry and row["borough"] != "Staten Island" and not row.get("browse_only"):
                row = row | {"browse_only": "ferry"}
            price = row.get("weekday_cents", {}).get(str(weekday), row["admission_cents"])
            hours = row["hours"][weekday]
            rows.append({
                **row, "hours": hours, "admission_cents": price,
                "price_kind": "free" if price == 0 else row.get("price_kind", "standard"),
                "available": bool(hours) and not row.get("browse_only"),
            })
        if on in self.booked_places:
            rows.extend(self.booked_places[on])
        if on in self.booked_durations:
            durations = self.booked_durations[on]
            for row in rows:
                if row["id"] in durations:
                    row["minutes"] = durations[row["id"]]
        return {"origin": origin, "starting_points": self.starting_points, "places": rows, "checked_on": self.data["checked_on"]}

    def load(self, on: date) -> DayData:
        return _planning_data(self.for_day(on), self.data.get("routing_version") == 2, on)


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


def load_midtown(on: date) -> DayData:
    """Fixed nine-place fixture for examples and reproducible benchmarks."""
    return LocalProvider(json.loads(MIDTOWN.read_text(encoding="utf-8"))).load(on)


class SubwayTravelTable(dict):
    """Resolve a candidate subway leg at its departure when validating commitments."""

    def __init__(self, table, coordinates, zones, on):
        super().__init__(table)
        self.coordinates = coordinates
        self.zones = zones
        self.on = on

    def at_departure(self, origin, destination, minute, option):
        if option.mode != "subway" or option.minutes == 0:
            return option
        return scheduled_option(self.coordinates[origin], self.zones[origin],
                                self.coordinates[destination], self.zones[destination],
                                self.on, minute, option.fare_cents)


def _planning_data(data: dict, citywide: bool = False, on=None) -> DayData:
    services = service_ids(on) if citywide else ()
    start = data["origin"]
    coordinates = {start["id"]: (start["lat"], start["lon"])}
    zones = {start["id"]: routing_zone(start)}
    places = {}
    for row in data["places"]:
        if not row["available"]:
            continue
        opens, closes = map(_minute, row["hours"].split("-"))
        key = row["id"]
        places[key] = Place(row["name"], row["minutes"], row["admission_cents"],
                            opens, closes, category=row["category"], place_id=key)
        zones[key] = routing_zone(row)
        coordinates[key] = (row["lat"], row["lon"])

    travel = {
        (a, b): (options(coordinates[a], zones[a], coordinates[b], zones[b], services) if citywide
                 else _options(_distance_km(coordinates[a], coordinates[b])))
        for a, b in permutations(coordinates, 2)
    }
    # A visit at the starting point needs no ride, even for taxi-only trips.
    if start["id"].startswith("start:"):
        attraction = start["id"].removeprefix("start:")
        if attraction in places:
            travel[start["id"], attraction] = [TravelOption(mode, 0) for mode in ("walk", "subway", "taxi", "ferry")]
    if citywide and covered(on):
        travel = SubwayTravelTable(travel, coordinates, zones, on)
    return start["id"], places, travel
