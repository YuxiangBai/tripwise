"""Plan consecutive dates, sharing one budget and one set of attraction IDs."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from tripwise.greedy import required_orders
from math import ceil

from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict, Schedule, TravelTable, evaluate_route
from tripwise.local_search import alternative_route, day_candidates, interactive_day
from tripwise.models import MODES, DayRequest, Place, Visit, MustVisits, must_ids
from tripwise.scoring import Scoring
from tripwise.replan import Preview, remaining_request, replan_after_delay

Loader = Callable[[date], tuple[str, dict[str, Place], TravelTable]]


@dataclass(frozen=True)
class Commitments:
    must_visit: MustVisits = None
    reservation: tuple[str, int] | None = None
    additional_reservations: tuple[tuple[str, int], ...] = ()

    @property
    def bookings(self):
        return ((self.reservation,) if self.reservation else ()) + self.additional_reservations

    @property
    def required(self) -> set[str]:
        keys = set(must_ids(self.must_visit))
        keys.update(key for key, _ in self.bookings)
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
    skipped: frozenset[str] = frozenset()
    route_omissions: tuple[str, ...] = ()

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
    origin_id: str | None = None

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
    for booking in day.bookings:
        if booking.start_minute < day.start_minute or booking.end_minute > day.end_minute:
            def clock(minute):
                return f"{minute // 60:02d}:{minute % 60:02d}"
            reason = (f"Reservation {clock(booking.start_minute)}–{clock(booking.end_minute)} is outside "
                      f"the planning hours {clock(day.start_minute)}–{clock(day.end_minute)}. "
                      "Adjust the daily hours or the reservation time.")
            return Conflict(booking.place.name, (reason,))
    if sum(places[key].duration_minutes for key in required) > day.end_minute - day.start_minute:
        if len(required) > 2:
            return Conflict("Required stops", ("The visits alone exceed the time available on this day.",))
    for first, second in zip(day.bookings, day.bookings[1:]):
        gap = second.start_minute - first.end_minute
        if gap < 0:
            return Conflict(second.place.name, (f"Overlaps {first.place.name} by {-gap} minutes.",))
        modes = [leg.minutes for leg in travel.get((first.place.key, second.place.key), ())
                 if leg.mode in day.allowed_modes]
        if modes and min(modes) > gap:
            return Conflict(second.place.name, (f"You have {gap} min after {first.place.name}. "
                                               f"Estimated travel takes at least {min(modes)} min.",))
    costs, failures = [], []
    for order in required_orders(day, origin, sorted(required), places, travel):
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
        bookings = tuple(Visit(places[key], start) for key, start in choices.bookings)
        day = DayRequest(start_minute, end_minute, budget_cents, allowed_modes,
                         choices.must_visit, excluded, bookings[0] if bookings else None,
                         additional_reservations=bookings[1:])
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
        result = interactive_day(request, day.origin, day.places, day.travel, ratings, style=style)
        if isinstance(result, Conflict):
            return Conflict(f"Day {i + 1} · {result.place_name}", result.reasons)
        current = PlannedDay(day.on, request, result.schedule, day.reserved_cents)
        planned.append(current)
        used.update(current.scheduled)
        remaining -= result.schedule.total_cents
        reserved -= day.reserved_cents
    return Trip(tuple(planned), budget_cents, ratings, style, excluded)


def _isolate_day(trip: Trip, index: int) -> tuple[PlannedDay, DayRequest]:
    """Only the selected date's visits and money are available for rescheduling."""
    if not 0 <= index < len(trip.days):
        raise ValueError("Choose a day in this trip.")
    current = trip.days[index]
    others = trip.days[:index] + trip.days[index + 1:]
    blocked = trip.excluded.union(*(d.scheduled for d in others))
    allowance = trip.budget_cents - sum(d.schedule.total_cents for d in others)
    return current, replace(current.request, excluded=blocked, budget_cents=allowance)


def preview_regeneration(
    trip: Trip, index: int, *, skip: frozenset[str] | None = None, load: Loader = load_midtown,
) -> tuple[Trip, Preview] | Conflict:
    """Rebuild a day's pending visits from the traveler's last confirmed position."""
    current, day = _isolate_day(trip, index)
    history = current.schedule.legs[:current.completed]
    pending = current.schedule.legs[current.completed:]
    if skip is None:
        skip = current.skipped
    flexible = {leg.visit.place.key for leg in pending
                if leg.visit.place.key not in must_ids(day.must_visit) and leg.visit not in day.bookings}
    if skip - (flexible | current.skipped):
        raise ValueError("Only upcoming optional stops on this day can be skipped.")
    if history and not pending and skip == current.skipped:
        return Conflict("Day complete", ("All scheduled visits on this date have been completed.",))

    origin, places, travel = load(current.on)
    location = history[-1].visit.place.key if history else origin
    now = current.resume_minute if current.resume_minute is not None else day.start_minute
    remaining = remaining_request(day, history, now, current.spent_cents)
    remaining = replace(remaining, excluded=remaining.excluded | skip)
    result = interactive_day(remaining, location, places, travel, trip.ratings, style=trip.style)
    if isinstance(result, Conflict):
        return result

    future = result.schedule
    if future.legs == pending and skip == current.skipped:
        # A deterministic optimizer can pick the same route again. Offer a real
        # alternative rather than treating a duplicate as a new suggestion.
        places = day_candidates(remaining, location, places, travel, trip.ratings)
        future = alternative_route(future, remaining, location, places, travel, trip.ratings, trip.style)
        if future is None:
            suggestion = ("Try skipping an optional stop or editing your trip." if flexible
                          else "Try editing the trip to allow more places, time or travel options.")
            return Conflict("No alternative found", (suggestion,))

    schedule = Schedule(history + future.legs, current.spent_cents + future.total_cents)
    changed = replace(current, schedule=schedule, skipped=frozenset(skip))
    updated = replace(trip, days=trip.days[:index] + (changed,) + trip.days[index + 1:])
    return updated, Preview(current.schedule, schedule, current.completed, now, current.spent_cents,
                            "regenerate")


def preview_booking(trip: Trip, index: int, place_id: str, start: int, end: int,
                    *, load: Loader) -> tuple[Trip, Preview] | Conflict:
    """Pin an upcoming stop to the traveler's ticket window on an isolated day."""
    current, day = _isolate_day(trip, index)
    if any(b.place.key == place_id and (b.start_minute, b.end_minute) == (start, end) for b in day.bookings):
        return Conflict(place_id, ("This booking already has those times.",))
    history = current.schedule.legs[:current.completed]
    pending = current.schedule.legs[current.completed:]
    target = next((leg.visit for leg in pending if leg.visit.place.key == place_id), None)
    if target is None:
        raise ValueError("Choose an upcoming stop on this day.")
    now = current.resume_minute if current.resume_minute is not None else day.start_minute
    if not now <= start < end <= day.end_minute:
        return Conflict(target.place.name, ("Choose a booking within the remaining hours of this day.",))

    origin, places, travel = load(current.on)
    location = history[-1].visit.place.key if history else origin
    booked = Visit(replace(places[place_id], duration_minutes=end - start), start)
    places = {**places, place_id: booked.place}
    bookings = tuple(b for b in day.bookings if b.place.key != place_id) + (booked,)
    def pin(request):
        return replace(request, reservation=bookings[0], additional_reservations=bookings[1:])
    remaining = remaining_request(pin(day), history, now, current.spent_cents)
    remaining = replace(remaining, excluded=remaining.excluded | current.skipped)
    required = set(must_ids(remaining.must_visit)) | {b.place.key for b in remaining.bookings}
    reserved = _reserve(remaining, location, places, travel, required)
    if isinstance(reserved, Conflict):
        return reserved
    schedule = current.schedule
    if (start, end) != (target.start_minute, target.end_minute):
        order = [places[leg.visit.place.key] for leg in pending]
        future = evaluate_route(remaining, location, order, travel,
                                penalty=Scoring(remaining, trip.ratings, trip.style).penalty)
        if isinstance(future, Conflict):
            result = interactive_day(remaining, location, places, travel, trip.ratings, style=trip.style)
            if isinstance(result, Conflict):
                return result
            future = result.schedule
        schedule = Schedule(history + future.legs, current.spent_cents + future.total_cents)
    changed = replace(current, request=pin(current.request),
                      schedule=schedule, reserved_cents=reserved)
    updated = replace(trip, days=trip.days[:index] + (changed,) + trip.days[index + 1:])
    return updated, Preview(current.schedule, schedule, current.completed, now, current.spent_cents, "booking")


def preview_trip_delay(
    trip: Trip, index: int, *, completed: int, delay_minutes: int,
    spent_cents: int | None = None, load: Loader = load_midtown,
) -> tuple[Trip, Preview] | Conflict:
    """Freeze the other dates, including any earlier spending corrections."""
    current, day = _isolate_day(trip, index)
    day = replace(day, excluded=day.excluded | current.skipped)
    if not current.completed <= completed <= len(current.schedule.legs):
        raise ValueError("Completed visits must be in order and within the itinerary.")
    if delay_minutes < 0:
        raise ValueError("Delay cannot be negative.")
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
