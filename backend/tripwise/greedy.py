"""Generate a single day by inserting one optional place at a time."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, islice, permutations

from tripwise.feasibility import Conflict, Schedule, TravelTable, evaluate_route
from tripwise.models import must_ids, DayRequest, Place
from tripwise.scoring import Scoring


@dataclass(frozen=True)
class Insertion:
    place: Place
    position: int
    score_gain: int
    added_minutes: int


@dataclass(frozen=True)
class Plan:
    schedule: Schedule
    score: int
    insertions: tuple[Insertion, ...] = ()


def candidate_stops(
    day: DayRequest, places: Mapping[str, Place], ratings: Mapping[str, int]
) -> tuple[list[str], list[Place]]:
    """Both search stages use the same required IDs and rated optional places."""
    required = list(must_ids(day.must_visit))
    required.extend(b.place.key for b in day.bookings if b.place.key not in required)

    optional = [
        place for key, place in sorted(places.items())
        if key not in required and key not in day.excluded and ratings.get(place.category, 0)
    ]
    return required, optional


def required_orders(day, origin, required, places, travel):
    """Enumerate small sets; try time-window and nearby-stop orders for larger days."""
    if len(required) <= 4:
        yield from permutations(required)
        return
    fixed = [b.place.key for b in day.bookings]
    flexible = sorted(key for key in required if key not in fixed)
    nearby = []
    remaining = set(flexible)
    last = origin
    while remaining:
        def travel_rank(key):
            minutes = min((leg.minutes for leg in travel.get((last, key), ())
                           if leg.mode in day.allowed_modes), default=1440)
            return minutes, key
        last = min(remaining, key=travel_rank)
        nearby.append(last)
        remaining.remove(last)
    orders = (nearby, sorted(flexible, key=lambda k: places[k].closes_minute - places[k].duration_minutes),
              sorted(flexible, key=lambda k: places[k].opens_minute), flexible)
    seen = set()
    for order in orders:
        # Keep bookings in time order and try inserting flexible stops into the gaps.
        for positions in islice(combinations(range(len(required)), len(order)), 128):
            flexible_slots = set(positions)
            anchors, visits = iter(fixed), iter(order)
            trial = tuple(next(visits) if i in flexible_slots else next(anchors) for i in range(len(required)))
            if trial not in seen:
                seen.add(trial)
                yield trial


def fill_gaps(
    start: Schedule,
    scoring: Scoring,
    origin: str,
    optional: list[Place],
    travel: TravelTable,
) -> Plan:
    """Insert rated stops while keeping the order of the starting visits."""
    day = scoring.day
    current = Plan(start, scoring.score(start))
    while True:
        order = [leg.visit.place for leg in current.schedule.legs]
        best = None
        best_rank = None
        for place in optional:
            if place in order:
                continue
            for i in range(len(order) + 1):
                trial = order[:i] + [place] + order[i:]
                schedule = evaluate_route(day, origin, trial, travel, penalty=scoring.penalty)
                if isinstance(schedule, Conflict):
                    continue

                score = scoring.score(schedule)
                gain = score - current.score
                # If a rated visit fits, offer at least one stop even on an expensive day.
                if gain <= 0 and order:
                    continue
                added = schedule.finish_minute(day) - current.schedule.finish_minute(day)
                # Filling a wait before a booking can add zero minutes to the day.
                rate = Fraction(gain, max(1, added)) if gain > 0 else Fraction(gain)
                rank = (rate, gain, -schedule.total_cents, -added)
                if best_rank is None or rank > best_rank:
                    step = Insertion(place, i, gain, added)
                    best = Plan(schedule, score, current.insertions + (step,))
                    best_rank = rank

        if best is None:
            return current
        current = best


def plan_day(
    day: DayRequest,
    origin: str,
    places: Mapping[str, Place],
    travel: TravelTable,
    ratings: Mapping[str, int],
    *,
    style: str | None = "balanced",
) -> Plan | Conflict:
    """Try orders of required stops, then grow each feasible route.

    Use the same ID keys for places, travel, must_visit and excluded.
    A missing category rating means zero interest. Required stops still apply.
    """
    scoring = Scoring(day, ratings, style)
    required, optional = candidate_stops(day, places, ratings)

    for key in required:
        if key not in places:
            return Conflict(key, ("Required place is unavailable for this day.",))
        if key in day.excluded:
            return Conflict(places[key].name, ("Required place is also excluded.",))

    plans = []
    failures = []
    # permutations([]) yields one empty order, so a day without commitments works too.
    for order in required_orders(day, origin, required, places, travel):
        stops = [places[key] for key in order]
        seed = evaluate_route(day, origin, stops, travel, penalty=scoring.penalty)
        if isinstance(seed, Conflict):
            failures.append(seed)
        else:
            plans.append(fill_gaps(seed, scoring, origin, optional, travel))

    if not plans:
        if len(failures) == 1:
            return failures[0]
        reasons = tuple(f"{c.place_name} — {reason}" for c in failures for reason in c.reasons)
        return Conflict("Required stops", reasons)
    return max(plans, key=lambda p: (p.score, -p.schedule.total_cents, -p.schedule.finish_minute(day)))
