"""Plan consecutive dates, sharing one budget and one set of attraction IDs."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import permutations
from math import ceil

from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict, Schedule, TravelTable, evaluate_route
from tripwise.local_search import optimize_day
from tripwise.models import MODES, DayRequest, Place, Visit
from tripwise.replan import Preview, replan_after_delay

Loader = Callable[[date], tuple[str, dict[str, Place], TravelTable]]


@dataclass(frozen=True)
class Commitments:
    must_visit: str | None = None
    reservation: tuple[str, int] | None = None

    @property
    def required(self) -> set[str]:
        keys = {self.must_visit} if self.must_visit is not None else set()
        if self.reservation:
            keys.add(self.reservation[0])
        return keys


@dataclass(frozen=True)
class _PreparedDay:
    on: date
    request: DayRequest
    origin: str
    places: Mapping[str, Place]
    travel: TravelTable
    reserved_cents: int


@dataclass(frozen=True)
class PlannedDay:
    on: date
    request: DayRequest
    schedule: Schedule
    reserved_cents: int
    completed: int = 0
    spent_cents: int = 0
    resume_minute: int | None = None

    @property
    def scheduled(self) -> set[str]:
        return {leg.visit.place.key for leg in self.schedule.legs}


@dataclass(frozen=True)
class Trip:
    days: tuple[PlannedDay, ...]
    budget_cents: int
    ratings: Mapping[str, int]
    style: str
    excluded: frozenset[str]

    @property
    def total_cents(self) -> int:
        # A day's total already includes spending through its last completed stop.
        return sum(d.schedule.total_cents for d in self.days)

    @property
    def spent_cents(self) -> int:
        return sum(d.spent_cents for d in self.days)


def _reserve(day: DayRequest, origin: str, places: Mapping[str, Place],
             travel: TravelTable, required: set[str]) -> int | Conflict:
    """Price just the commitments. The evaluator defaults to cheapest feasible transport."""
    costs, failures = [], []
    for order in permutations(sorted(required)):
        route = evaluate_route(day, origin, [places[k] for k in order], travel)
        if isinstance(route, Conflict):
            failures.append(route)
        else:
            costs.append(route.total_cents)
    return min(costs) if costs else failures[0]


def plan_trip(
    on: date, commitments: Sequence[Commitments], *, start_minute: int, end_minute: int,
    budget_cents: int, ratings: Mapping[str, int], allowed_modes: frozenset[str] = MODES,
    style: str = "balanced", excluded: frozenset[str] = frozenset(), load: Loader = load_midtown,
) -> Trip | Conflict:
    """Price every day's commitments first, then plan in chronological order."""
    if not 1 <= len(commitments) <= 5:
        raise ValueError("Choose one to five days.")
    if on > date.max - timedelta(days=len(commitments) - 1):
        raise ValueError("Trip ends outside the supported date range.")

    protected = set()
    prepared = []
    for i, choices in enumerate(commitments):
        when = on + timedelta(days=i)
        label = f"Day {i + 1} ({when})"
        origin, places, travel = load(when)
        for key in sorted(choices.required):
            if key not in places:
                return Conflict(label, (f"{key} is closed on this date.",))
            name = places[key].name
            if key in protected:
                return Conflict(label, (f"{name} is required on another day. Choose it only once.",))
            if key in excluded:
                return Conflict(label, (f"{name} is excluded from the trip.",))
        protected.update(choices.required)
        booking = choices.reservation
        day = DayRequest(start_minute, end_minute, budget_cents, allowed_modes,
                         choices.must_visit, excluded, Visit(places[booking[0]], booking[1]) if booking else None)
        cost = _reserve(day, origin, places, travel, choices.required)
        if isinstance(cost, Conflict):
            return Conflict(f"{label} · {cost.place_name}", cost.reasons)
        prepared.append(_PreparedDay(when, day, origin, places, travel, cost))

    remaining = budget_cents
    reserved = sum(d.reserved_cents for d in prepared)
    if reserved > remaining:
        return Conflict("Trip budget", (f"Required visits and travel need ${reserved / 100:.2f} in total.",))

    used = set()
    planned = []
    for i, day in enumerate(prepared):
        days_left = len(prepared) - i
        share = (remaining - reserved) // days_left
        blocked = excluded | used | (protected - commitments[i].required)
        # Spread a small catalog across dates instead of exhausting it on day one.
        available = {
            key for future in prepared[i:] for key, place in future.places.items()
            if key not in excluded and key not in used and (ratings.get(place.category) or key in protected)
        }
        limit = max(len(commitments[i].required), ceil(len(available) / days_left))
        request = replace(day.request, budget_cents=day.reserved_cents + share, excluded=blocked,
                          stop_limit=limit if days_left > 1 else None)
        result = optimize_day(request, day.origin, day.places, day.travel, ratings, style=style)
        if isinstance(result, Conflict):
            return Conflict(f"Day {i + 1} · {result.place_name}", result.reasons)
        current = PlannedDay(day.on, request, result.schedule, day.reserved_cents)
        planned.append(current)
        used.update(current.scheduled)
        remaining -= result.schedule.total_cents
        reserved -= day.reserved_cents
    return Trip(tuple(planned), budget_cents, ratings, style, excluded)


def preview_trip_delay(
    trip: Trip, index: int, *, completed: int, delay_minutes: int,
    spent_cents: int | None = None, load: Loader = load_midtown,
) -> tuple[Trip, Preview] | Conflict:
    """Freeze the other dates, including any earlier spending corrections."""
    if not 0 <= index < len(trip.days):
        raise ValueError("Choose a day in this trip.")
    current = trip.days[index]
    if not current.completed <= completed <= len(current.schedule.legs):
        raise ValueError("Completed visits must be in order and within the itinerary.")
    if delay_minutes < 0:
        raise ValueError("Delay cannot be negative.")
    others = trip.days[:index] + trip.days[index + 1:]
    blocked = trip.excluded.union(*(d.scheduled for d in others))
    allowance = trip.budget_cents - sum(d.schedule.total_cents for d in others)
    day = replace(current.request, excluded=blocked, budget_cents=allowance)
    if current.resume_minute is not None and completed == current.completed:
        finish = current.schedule.legs[completed - 1].visit.end_minute if completed else day.start_minute
        delay_minutes += current.resume_minute - finish
    origin, places, travel = load(current.on)
    preview = replan_after_delay(day, origin, places, travel, trip.ratings, current.schedule,
                                 completed=completed, delay_minutes=delay_minutes,
                                 spent_cents=spent_cents, style=trip.style)
    if isinstance(preview, Conflict):
        return preview
    changed = replace(current, schedule=preview.updated, completed=completed,
                      spent_cents=preview.spent_cents, resume_minute=preview.resume_minute)
    return replace(trip, days=trip.days[:index] + (changed,) + trip.days[index + 1:]), preview
