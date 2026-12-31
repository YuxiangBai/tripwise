"""Replan at a stop boundary. Completed visits are history, never search candidates."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from tripwise.feasibility import Conflict, Leg, Schedule, TravelTable, evaluate_route
from tripwise.greedy import candidate_stops, fill_gaps
from tripwise.local_search import day_candidates, interactive_day
from tripwise.models import must_ids, DayRequest, Place
from tripwise.scoring import Scoring


@dataclass(frozen=True)
class Change:
    before: Leg | None
    after: Leg | None


@dataclass(frozen=True)
class Preview:
    original: Schedule
    updated: Schedule
    completed: int
    resume_minute: int
    spent_cents: int
    method: str
    original_conflict: Conflict | None = None

    @property
    def changes(self) -> tuple[Change, ...]:
        """Match by place ID so a removal doesn't look like a shift of every later stop."""
        before = {leg.visit.place.key: leg for leg in self.original.legs[self.completed:]}
        after = {leg.visit.place.key: leg for leg in self.updated.legs[self.completed:]}
        return tuple(Change(before.get(key), after.get(key))
                     for key in dict.fromkeys([*before, *after])
                     if before.get(key) != after.get(key))


def _stability(original: list[Place], candidate: Schedule) -> tuple[int, int]:
    """On score ties, retain more original stops, then prefer fewer additions."""
    keys = {p.key for p in original}
    retained = sum(leg.visit.place.key in keys for leg in candidate.legs)
    return retained, -(len(candidate.legs) - retained)


def _repair(
    original: list[Place], scoring: Scoring, origin: str,
    places: Mapping[str, Place], travel: TravelTable,
) -> Schedule | None:
    """Remove optional visits while preserving the relative order of survivors."""
    day = scoring.day
    required, optional = candidate_stops(day, places, scoring.ratings)
    stops = original.copy()
    while True:
        removable = [i for i, place in enumerate(stops) if place.key not in required]
        if not removable:
            return None

        candidates = []
        for i in removable:
            trial = stops[:i] + stops[i + 1:]
            result = evaluate_route(day, origin, trial, travel, penalty=scoring.penalty)
            if isinstance(result, Schedule):
                candidates.append(result)
        if candidates:
            seed = max(candidates, key=scoring.score)
            return fill_gaps(seed, scoring, origin, optional, travel).schedule

        # No single deletion suffices. Drop the least preferred optional stop and retry.
        drop = min(removable, key=lambda i: scoring.ratings.get(stops[i].category, 0))
        stops.pop(drop)


def remaining_request(day: DayRequest, history: tuple[Leg, ...], now: int, spent: int) -> DayRequest:
    """Remove completed commitments and deduct actual spending exactly once."""
    visited = {leg.visit.place.key for leg in history}
    excluded = day.excluded | visited
    if any(leg.travel.mode == "ferry" for leg in history):
        excluded = excluded | {"staten-island-ferry"}
    modes = day.allowed_modes
    if "staten-island-ferry" in visited:
        modes = modes - {"ferry"}
    return replace(
        day,
        allowed_modes=modes,
        start_minute=now,
        budget_cents=day.budget_cents - spent,
        stop_limit=None if day.stop_limit is None else day.stop_limit - len(history),
        excluded=excluded,
        must_visit=tuple(key for key in must_ids(day.must_visit) if key not in visited),
        reservation=None,
        additional_reservations=tuple(b for b in day.bookings if b.place.key not in visited),
    )


def replan_after_delay(
    day: DayRequest,
    origin: str,
    places: Mapping[str, Place],
    travel: TravelTable,
    ratings: Mapping[str, int],
    original: Schedule,
    *,
    completed: int,
    delay_minutes: int,
    spent_cents: int | None = None,
    style: str | None = "balanced",
) -> Preview | Conflict:
    """Preview a delay after the first 'completed' visits of a valid schedule.

    The traveler is still at the last completed stop (or the starting point).
    If supplied, spent_cents is cumulative actual spending through that stop.
    """
    if not 0 <= completed <= len(original.legs) or delay_minutes < 0:
        raise ValueError("Check the completed visit count and delay.")
    history = original.legs[:completed]
    pending = original.legs[completed:]
    location = history[-1].visit.place.key if history else origin
    now = (history[-1].visit.end_minute if history else day.start_minute) + delay_minutes
    # Subtract only pending costs so an earlier spending correction survives another replan.
    planned_spent = original.total_cents - sum(
        leg.travel.fare_cents + leg.visit.place.admission_cents for leg in pending
    )
    spent = planned_spent if spent_cents is None else spent_cents
    if spent < 0:
        raise ValueError("Spending cannot be negative.")
    if spent > day.budget_cents:
        return Conflict("Spending so far", ("The amount entered is more than this day’s available budget. Check your spending amount or edit the trip budget.",))
    if now > day.end_minute:
        return Conflict("Day finish time", ("With this delay, you would resume after your day ends. Check the delay or extend your trip hours.",))
    if delay_minutes == 0 and spent == planned_spent:
        return Preview(original, original, completed, now, spent, "unchanged")

    remaining = remaining_request(day, history, now, spent)
    scoring = Scoring(remaining, ratings, style)
    order = [leg.visit.place for leg in pending]
    replay = evaluate_route(remaining, location, order, travel, penalty=scoring.penalty)
    if isinstance(replay, Schedule):
        method, future = "replay", replay
    else:
        shortlist = day_candidates(remaining, location, places, travel, ratings)
        repair = _repair(order, scoring, location, shortlist, travel)
        rebuilt = interactive_day(remaining, location, places, travel, ratings, style=style)
        if isinstance(rebuilt, Conflict):
            if repair is None:
                return rebuilt
            method, future = "repair", repair
        else:
            method, future = "rebuild", rebuilt.schedule
            if repair is not None:
                repair_rank = scoring.score(repair), _stability(order, repair)
                rebuild_rank = rebuilt.score, _stability(order, future)
                if repair_rank >= rebuild_rank:
                    method, future = "repair", repair

    updated = Schedule(history + future.legs, spent + future.total_cents)
    return Preview(original, updated, completed, now, spent, method,
                   replay if isinstance(replay, Conflict) else None)
