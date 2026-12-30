"""Reference search for small, single-day benchmarks."""

from collections.abc import Mapping
from dataclasses import dataclass
from time import monotonic

from tripwise.feasibility import Schedule, TravelTable, extend_schedule
from tripwise.greedy import candidate_stops
from tripwise.models import DayRequest, Place
from tripwise.scoring import Scoring, UNITS_PER_STAR


@dataclass(frozen=True)
class ExactResult:
    schedule: Schedule | None
    score: int | None
    explored: int
    pruned: int
    timed_out: bool

    @property
    def optimal(self) -> bool:
        return not self.timed_out and self.schedule is not None


def _upper_bound(
    scoring: Scoring, schedule: Schedule, score: int, remaining: tuple[Place, ...],
    required: frozenset[str],
) -> int | None:
    """Optimistic final score, or None if even the commitments cannot fit."""
    day = scoring.day
    now = schedule.finish_minute(day)
    minutes = day.end_minute - now
    cents = day.budget_cents - schedule.total_cents
    slots = len(remaining) if day.stop_limit is None else day.stop_limit - len(schedule.legs)
    durations, ratings = [], []
    for place in remaining:
        if place.key in required:
            if day.reservation and place == day.reservation.place and now > day.reservation.start_minute:
                return None
            minutes -= place.duration_minutes
            cents -= place.admission_cents
            slots -= 1
        else:
            durations.append(place.duration_minutes)
            ratings.append(scoring.ratings[place.category])
    if min(minutes, cents, slots) < 0:
        return None

    # Even with instant travel, at most k optional visits fit. Give those slots
    # the highest ratings regardless of duration and charge no future penalties.
    k = 0
    for duration in sorted(durations):
        if duration > minutes or k == slots:
            break
        minutes -= duration
        k += 1
    return score + sum(sorted(ratings, reverse=True)[:k]) * UNITS_PER_STAR


def solve_exact(
    day: DayRequest,
    origin: str,
    places: Mapping[str, Place],
    travel: TravelTable,
    ratings: Mapping[str, int],
    *,
    style: str | None = "balanced",
    prune: bool = False,
    time_limit: float | None = None,
) -> ExactResult:
    """Backtrack over stop orders and modes, optionally using branch and bound.

    The time limit is in seconds. On timeout return only the best complete
    itinerary found so far. A tie in score needs no further tie-breaking.
    """
    if time_limit is not None and time_limit < 0:
        raise ValueError("Time limit must be nonnegative.")
    deadline = None if time_limit is None else monotonic() + time_limit
    scoring = Scoring(day, ratings, style)
    required, optional = candidate_stops(day, places, ratings)
    if (any(key not in places or key in day.excluded for key in required)
            or day.reservation and places[day.reservation.place.key] != day.reservation.place):
        return ExactResult(None, None, 0, 0, False)

    best = best_score = None
    explored = pruned = 0
    timed_out = False

    def visit(current: str, schedule: Schedule, remaining: tuple[Place, ...],
              pending: frozenset[str]) -> None:
        nonlocal best, best_score, explored, pruned, timed_out
        if deadline is not None and monotonic() >= deadline:
            timed_out = True
            return
        explored += 1
        score = scoring.score(schedule)
        # Stopping early can beat every extension, even when more stops fit.
        if schedule.legs and not pending and (best_score is None or score > best_score):
            best, best_score = schedule, score
        if not remaining or len(schedule.legs) == day.stop_limit:
            return
        if prune:
            bound = _upper_bound(scoring, schedule, score, remaining, pending)
            if bound is None or (best_score is not None and bound <= best_score):
                pruned += 1
                return

        for i, place in enumerate(remaining):
            for option in travel.get((current, place.key), ()):
                if option.mode not in day.allowed_modes:
                    continue
                child = extend_schedule(day, schedule, option, place)
                if isinstance(child, Schedule):
                    visit(place.key, child, remaining[:i] + remaining[i+1:], pending - {place.key})
                    if timed_out:
                        return

    candidates = tuple(places[key] for key in required) + tuple(optional)
    visit(origin, Schedule(), candidates, frozenset(required))
    # As in greedy, offer a visit whenever possible, even for a negative score.
    if best is None and not required and not timed_out:
        best, best_score = Schedule(), 0
    return ExactResult(best, best_score, explored, pruned, timed_out)
