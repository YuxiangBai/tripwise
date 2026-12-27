"""Check a fixed order of stops using time-independent, one-way travel estimates."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from tripwise.models import DayRequest, Place, TravelOption, Visit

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

    @property
    def travel_minutes(self) -> int:
        return sum(leg.travel.minutes for leg in self.legs)

    @property
    def wait_minutes(self) -> int:
        return sum(leg.wait_minutes for leg in self.legs)


@dataclass(frozen=True)
class Conflict:
    place_name: str
    reasons: tuple[str, ...]


def _check_stops(day: DayRequest, stops: Sequence[Place]) -> Conflict | None:
    seen = set()
    for place in stops:
        if place.name in seen:
            return Conflict(place.name, ("Duplicate visit.",))
        if place.name in day.excluded:
            return Conflict(place.name, ("This place is excluded.",))
        seen.add(place.name)

    if day.must_visit is not None and day.must_visit not in seen:
        return Conflict(day.must_visit, ("Missing required visit.",))
    if day.reservation and day.reservation.place not in stops:
        return Conflict(day.reservation.place.name, ("Missing reservation.",))
    return None


def _add_stop(
    day: DayRequest,
    schedule: Schedule,
    departure: int,
    travel: TravelOption,
    place: Place,
) -> Schedule | str:
    """Try one way of reaching the next stop. Return a reason if it fails."""
    arrival = departure + travel.minutes
    start = max(arrival, place.opens_minute)
    if day.reservation and place == day.reservation.place:
        start = day.reservation.start_minute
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


def evaluate_route(
    day: DayRequest,
    origin: str,
    stops: Sequence[Place],
    travel: TravelTable,
) -> Schedule | Conflict:
    """Find the cheapest feasible schedule for this order, breaking ties by finish time.

    Place names are unique keys in the example catalog. Each leg needs an
    explicit travel option, even for a zero-minute walk. Waiting is free.
    """
    conflict = _check_stops(day, stops)
    if conflict:
        return conflict

    # At each possible departure minute, keep the cheapest way to get there.
    # A later but cheaper departure may still be useful for the next stop.
    schedules = {day.start_minute: Schedule()}
    for place in stops:
        options = [
            option for option in travel.get((origin, place.name), ())
            if option.mode in day.allowed_modes
        ]
        if not options:
            return Conflict(place.name, (f"No allowed travel option from {origin}.",))

        next_schedules: dict[int, Schedule] = {}
        reasons = set()
        for departure, schedule in schedules.items():
            for option in options:
                result = _add_stop(day, schedule, departure, option, place)
                if isinstance(result, str):
                    time = f"{departure // 60:02d}:{departure % 60:02d}"
                    reasons.add(f"{option.mode} at {time}: {result}")
                    continue

                finish = result.legs[-1].visit.end_minute
                existing = next_schedules.get(finish)
                if existing is None or result.total_cents < existing.total_cents:
                    next_schedules[finish] = result

        if not next_schedules:
            return Conflict(place.name, tuple(sorted(reasons)))
        schedules = next_schedules
        origin = place.name

    best = min(schedules, key=lambda minute: (schedules[minute].total_cents, minute))
    return schedules[best]
