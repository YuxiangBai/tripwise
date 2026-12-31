"""Request-scoped Google travel estimates for the selected legs before a booking."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from math import ceil, isfinite
from time import monotonic
from zoneinfo import ZoneInfo

from tripwise import google_quota
from tripwise.catalog import routing_zone
from tripwise.subway_timetable import covered, scheduled_option

import httpx

from tripwise.feasibility import Conflict, Schedule, extend_schedule, travel_departure
from tripwise.models import must_ids
from tripwise.replan import remaining_request

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
NYC = ZoneInfo("America/New_York")


def waypoint(place):
    return {"location": {"latLng": {"latitude": place["lat"], "longitude": place["lon"]}}}


def seconds(value):
    if not isinstance(value, str) or not value.endswith("s"):
        raise ValueError("Missing route duration")
    number = float(value[:-1])
    if not isfinite(number) or number < 0:
        raise ValueError("Invalid route duration")
    return number


class RouteChecks:
    """Reuse identical checks within one generation or preview; cap quota and latency."""

    def __init__(self, key, client):
        self.key = key
        self.client = client
        self.cache = {}
        self.remaining = 12
        self.deadline = monotonic() + 12

    def estimate(self, origin, destination, on, minute, option):
        mode = option.mode
        if origin["id"] == "start:" + destination["id"]:
            return option
        if mode == "subway":
            if not covered(on):
                return option
            return scheduled_option((origin["lat"], origin["lon"]), routing_zone(origin),
                                    (destination["lat"], destination["lon"]), routing_zone(destination),
                                    on, minute, option.fare_cents)
        if not self.key or mode not in {"walk", "taxi"}:
            return option
        depart = datetime.combine(on, time(), NYC) + timedelta(minutes=minute)
        if mode == "taxi":
            depart += timedelta(minutes=5)  # Local taxi pickup allowance.
        key = (origin["id"], destination["id"], mode, depart if mode != "walk" else None)
        if key in self.cache:
            return self.cache[key]
        timeout = min(3, self.deadline - monotonic())
        if self.remaining <= 0 or timeout <= 0 or google_quota.paused("routes", self.key):
            return option
        body = {"origin": waypoint(origin), "destination": waypoint(destination),
                "travelMode": {"walk": "WALK", "taxi": "DRIVE"}[mode]}
        fields = "routes.duration"
        if mode == "taxi":
            if depart < datetime.now(UTC):
                return option
            body.update(departureTime=depart.isoformat(), routingPreference="TRAFFIC_AWARE")
        self.remaining -= 1
        try:
            response = self.client.post(ROUTES_URL, json=body, headers={
                "X-Goog-Api-Key": self.key, "X-Goog-FieldMask": fields}, timeout=timeout)
            if response.status_code == 429:
                google_quota.pause("routes", self.key, response.headers.get("Retry-After"))
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Invalid route response")
            routes = payload.get("routes", [])
            checked = self.parse(routes[0], option) if routes else None
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, OverflowError):
            # A failed lookup isn't a zero-minute trip. Continue with labeled local estimates.
            self.remaining = 0
            checked = option
        self.cache[key] = checked
        return checked

    @staticmethod
    def parse(route, option):
        duration = seconds(route["duration"])
        via = ""
        if option.mode == "taxi":
            duration += 300
            via = "Includes 5 min estimated pickup"
        return replace(option, minutes=ceil(duration / 60), access_walk_minutes=0,
                       via=via, source="google")


def check_day(day, budget, provider, checks):
    history = day.schedule.legs[:day.completed]
    pending = day.schedule.legs[day.completed:]
    fixed = {b.place.key for b in day.request.bookings}
    if not any(leg.visit.place.key in fixed for leg in pending):
        return day
    catalog = provider.for_day(day.on)
    points = {p["id"]: p for p in [catalog["origin"], *catalog["places"]]}
    origin = history[-1].visit.place.key if history else catalog["origin"]["id"]
    now = day.resume_minute if day.resume_minute is not None else day.request.start_minute
    request = remaining_request(replace(day.request, budget_cents=budget), history, now, day.spent_cents)
    protected = fixed | set(must_ids(request.must_visit))
    order = [leg.visit.place for leg in pending]
    preferred = {leg.visit.place.key: leg.travel.mode for leg in pending}
    _, _, table = provider.load(day.on)
    removed = []
    while True:
        schedule = Schedule()
        last = origin
        optional_since_booking = []
        last_booking = max(i for i, place in enumerate(order) if place.key in fixed)
        for index, place in enumerate(order):
            ready = schedule.finish_minute(request)
            modes = sorted(table.get((last, place.key), ()),
                           key=lambda leg: (leg.mode != preferred[place.key], leg.minutes))
            reasons = []
            for leg in modes:
                if leg.mode not in request.allowed_modes:
                    continue
                departure = travel_departure(request, ready, leg.minutes)
                if index <= last_booking:
                    mode = leg.mode
                    base = leg
                    leg = checks.estimate(points[last], points[place.key], day.on, departure, base)
                    if leg and travel_departure(request, departure, leg.minutes) != departure:
                        departure = request.lunch[1]
                        leg = checks.estimate(points[last], points[place.key], day.on, departure, base)
                if leg is None:
                    reasons.append("No scheduled subway connection reaches this stop in time. Allow another travel option or change the time." if mode == "subway"
                                   else "No route was found for this way of traveling. Choose another travel option or starting point.")
                    continue
                result = extend_schedule(request, schedule, leg, place, departure)
                if isinstance(result, Schedule):
                    schedule = result
                    break
                if leg.source == "mta":
                    reasons.append(f"Leaving at {departure // 60:02d}:{departure % 60:02d}, the scheduled subway journey "
                                   f"reaches {place.name} at {(departure + leg.minutes) // 60:02d}:{(departure + leg.minutes) % 60:02d}. {result}")
                    continue
                source = "Google Routes" if leg.source == "google" else "TripWise"
                reasons.append(f"{source} estimates {leg.minutes} min by {leg.mode}. {result}")
            else:
                if place.key not in protected:
                    drop = index
                elif optional_since_booking:
                    drop = optional_since_booking[-1]
                else:
                    return Conflict(place.name, tuple(reasons) or ("Your selected travel options can’t reach this stop. Choose another way to get there.",))
                removed.append(order.pop(drop).name)
                break
            if place.key in fixed:
                optional_since_booking.clear()
            elif place.key not in protected:
                optional_since_booking.append(index)
            last = place.key
        else:
            return replace(day, schedule=Schedule(history + schedule.legs, day.spent_cents + schedule.total_cents),
                           route_omissions=tuple(removed))


@contextmanager
def route_checks(key):
    with httpx.Client() as client:
        yield RouteChecks(key, client)


def check_bookings(trip, indices, provider, key, *, checks=None):
    if provider.data.get("routing_version") != 2:
        return trip
    indices = [i for i in indices if trip.days[i].request.bookings and
               (key or any(leg.travel.mode == "subway" for leg in trip.days[i].schedule.legs[trip.days[i].completed:]))]
    if not indices:
        return trip
    if checks is None:
        with route_checks(key) as checks:
            return check_bookings(trip, indices, provider, key, checks=checks)
    days = list(trip.days)
    for i in indices:
        budget = trip.budget_cents - sum(d.schedule.total_cents for j, d in enumerate(days) if j != i)
        day = check_day(days[i], budget, provider, checks)
        if isinstance(day, Conflict):
            return Conflict(f"Day {i + 1} · {day.place_name}", day.reasons)
        days[i] = day
    return replace(trip, days=tuple(days))
