"""Check a fixed order of stops using time-independent, one-way travel estimates."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from tripwise.models import must_ids, DayRequest, Place, TravelOption, Visit

TravelTable = Mapping[tuple[str, str], Sequence[TravelOption]]


@dataclass(frozen=True)
class Leg:
    travel: TravelOption
    arrival_minute: int
    visit: Visit

    @property
    def wait_minutes(self) -> int:
        return self.visit.start_minute - self.arrival_minute


@dataclass(frozen=True)
class Schedule:
    legs: tuple[Leg, ...] = ()
    total_cents: int = 0

    def finish_minute(self, day: DayRequest) -> int:
        return self.legs[-1].visit.end_minute if self.legs else day.start_minute

    @property
    def travel_minutes(self) -> int:
        return sum(leg.travel.minutes for leg in self.legs)

    @property
    def wait_minutes(self) -> int:
        return sum(leg.wait_minutes for leg in self.legs)

    @property
    def walking_minutes(self) -> int:
        return sum(leg.travel.walking_minutes for leg in self.legs)


@dataclass(frozen=True)
class Conflict:
    place_name: str
    reasons: tuple[str, ...]


def _check_stops(day: DayRequest, stops: Sequence[Place]) -> Conflict | None:
    if day.stop_limit is not None and len(stops) > day.stop_limit:
        return Conflict("Day", ("Visit limit reached for this date.",))
    seen = set()
    for place in stops:
        if place.key in seen:
            return Conflict(place.name, ("Duplicate visit.",))
        if place.key in day.excluded:
            return Conflict(place.name, ("This place is excluded.",))
        seen.add(place.key)

    for key in must_ids(day.must_visit):
        if key not in seen:
            return Conflict(key, ("Missing required visit.",))
    for booking in day.bookings:
        if booking.place not in stops:
            return Conflict(booking.place.name, ("Missing reservation.",))
    return None


def extend_schedule(
    day: DayRequest,
    schedule: Schedule,
    travel: TravelOption,
    place: Place,
) -> Schedule | str:
    """Try one way of reaching the next stop. Return a reason if it fails."""
    if place.key == "staten-island-ferry":
        crossed = travel.mode == "ferry" or any(leg.travel.mode == "ferry" for leg in schedule.legs)
    elif travel.mode == "ferry":
        crossed = any(leg.visit.place.key == "staten-island-ferry" for leg in schedule.legs)
    else:
        crossed = False
    if crossed:
        return "Choose the sightseeing round trip or use the crossing to visit Staten Island."
    arrival = schedule.finish_minute(day) + travel.minutes
    start = max(arrival, place.opens_minute)
    booking = next((b for b in day.bookings if b.place == place), None)
    if booking:
        start = booking.start_minute
        if start < place.opens_minute:
            return "Reservation starts before opening."
        if arrival > start:
            return f"Misses the reservation by {arrival - start} min."

    visit = Visit(place, start)
    if visit.end_minute > place.closes_minute:
        return f"Visit ends {visit.end_minute - place.closes_minute} min after closing."
    if visit.end_minute > day.end_minute:
        return f"Visit exceeds the day by {visit.end_minute - day.end_minute} min."

    total = schedule.total_cents + travel.fare_cents + place.admission_cents
    if total > day.budget_cents:
        dollars, cents = divmod(total - day.budget_cents, 100)
        return f"Over budget by ${dollars}.{cents:02d}."

    leg = Leg(travel, arrival, visit)
    return Schedule(schedule.legs + (leg,), total)


def _keep_tradeoffs(
    candidates: list[Schedule], penalty: Callable[[Schedule], int]
) -> list[Schedule]:
    """Same location and finish time. Keep a pricier route only if its penalty falls."""
    kept = []
    best = None
    for schedule in sorted(candidates, key=lambda s: (s.total_cents, penalty(s))):
        value = penalty(schedule)
        if best is None or value < best:
            kept.append(schedule)
            best = value
    return kept


def evaluate_route(
    day: DayRequest,
    origin: str,
    stops: Sequence[Place],
    travel: TravelTable,
    *,
    penalty: Callable[[Schedule], int] = lambda schedule: schedule.total_cents,
) -> Schedule | Conflict:
    """Minimize an additive penalty (default: cost) for a fixed order of stops.

    Use Place.key for travel, must-visit and exclusion keys. Each leg needs an
    explicit travel option, even for a zero-minute walk. Waiting is free.
    """
    conflict = _check_stops(day, stops)
    if conflict:
        return conflict

    schedules = [Schedule()]
    for place in stops:
        options = [
            option for option in travel.get((origin, place.key), ())
            if option.mode in day.allowed_modes
        ]
        if not options:
            return Conflict(place.name, (f"No allowed travel option from {origin}.",))

        by_finish: dict[int, list[Schedule]] = {}
        reasons = set()
        for schedule in schedules:
            for option in options:
                result = extend_schedule(day, schedule, option, place)
                if isinstance(result, str):
                    departure = schedule.finish_minute(day)
                    time = f"{departure // 60:02d}:{departure % 60:02d}"
                    reasons.add(f"{option.mode} at {time}: {result}")
                    continue

                finish = result.legs[-1].visit.end_minute
                by_finish.setdefault(finish, []).append(result)

        if not by_finish:
            return Conflict(place.name, tuple(sorted(reasons)))
        schedules = []
        for candidates in by_finish.values():
            schedules.extend(_keep_tradeoffs(candidates, penalty))
        origin = place.key

    return min(schedules, key=lambda s: (penalty(s), s.total_cents, s.finish_minute(day)))
