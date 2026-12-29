"""Improve the greedy route by testing small edits against the full day's constraints."""

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from itertools import combinations, permutations
from time import monotonic

from tripwise.feasibility import Conflict, Schedule, TravelTable, evaluate_route
from tripwise.greedy import Plan, candidate_stops, plan_day
from tripwise.models import DayRequest, Place
from tripwise.scoring import Scoring


@dataclass(frozen=True)
class Improvement:
    move: str
    schedule: Schedule
    score: int


@dataclass(frozen=True)
class SearchResult:
    greedy: Plan
    improvements: tuple[Improvement, ...]
    evaluated: int
    timed_out: bool

    @property
    def schedule(self) -> Schedule:
        return self.improvements[-1].schedule if self.improvements else self.greedy.schedule

    @property
    def score(self) -> int:
        return self.improvements[-1].score if self.improvements else self.greedy.score


Order = tuple[Place, ...]


def _neighbors(order: Order, unused: Order, required: Collection[str]) -> Iterator[tuple[str, Order]]:
    """Propose small changes. A required stop may move but must stay in the route."""
    n = len(order)
    for i, j in combinations(range(n), 2):
        swapped = list(order)
        swapped[i], swapped[j] = swapped[j], swapped[i]
        yield "swap", tuple(swapped)

        # Reversals of two or three stops are already covered by swaps.
        if j - i >= 3:
            yield "2-opt", order[:i] + order[i:j + 1][::-1] + order[j + 1:]

    for i, stop in enumerate(order):
        shorter = order[:i] + order[i + 1:]
        for j in range(n):
            if abs(i - j) > 1:
                yield "relocate", shorter[:j] + (stop,) + shorter[j:]

    # A previous improvement may have opened up room for another visit.
    for new in unused:
        for i in range(n + 1):
            yield "insert", order[:i] + (new,) + order[i:]

    for i, old in enumerate(order):
        if old.key in required:
            continue
        for new in unused:
            yield "replace", order[:i] + (new,) + order[i + 1:]
        # Try both orders. Neither individual replacement has to improve the score.
        for pair in permutations(unused, 2):
            yield "one-for-two", order[:i] + pair + order[i + 1:]


def alternative_route(
    current: Schedule, day: DayRequest, origin: str, places: Mapping[str, Place],
    travel: TravelTable, ratings: Mapping[str, int], style: str,
) -> Schedule | None:
    """Find the highest-scoring feasible neighbor even if the original scores better."""
    scoring = Scoring(day, ratings, style)
    required, optional = candidate_stops(day, places, ratings)
    order = tuple(leg.visit.place for leg in current.legs)
    unused = tuple(p for p in optional if p not in order)
    best = None
    best_rank = None
    for _, trial in _neighbors(order, unused, required):
        schedule = evaluate_route(day, origin, trial, travel, penalty=scoring.penalty)
        if isinstance(schedule, Conflict):
            continue
        rank = (scoring.score(schedule), -schedule.total_cents, -schedule.finish_minute(day))
        if best_rank is None or rank > best_rank:
            best, best_rank = schedule, rank
    return best


def optimize_day(
    day: DayRequest,
    origin: str,
    places: Mapping[str, Place],
    travel: TravelTable,
    ratings: Mapping[str, int],
    *,
    style: str | None = "balanced",
    time_limit: float | None = None,
) -> SearchResult | Conflict:
    """Start from greedy and accept the best strict improvement in each pass.

    The optional limit in seconds covers local search only. Check it between
    route evaluations so an interruption always leaves a complete schedule.
    """
    if time_limit is not None and time_limit < 0:
        raise ValueError("Time limit must be nonnegative.")
    greedy = plan_day(day, origin, places, travel, ratings, style=style)
    if isinstance(greedy, Conflict):
        return greedy

    deadline = None if time_limit is None else monotonic() + time_limit
    scoring = Scoring(day, ratings, style)
    required, optional = candidate_stops(day, places, ratings)

    current: Plan | Improvement = greedy
    improvements = []
    # The score for a given order is fixed. A rejected order can't beat a later, higher score.
    seen = {tuple(leg.visit.place for leg in greedy.schedule.legs)}
    while True:
        order = tuple(leg.visit.place for leg in current.schedule.legs)
        unused = tuple(p for p in optional if p not in order)
        best: Improvement | None = None
        best_score = current.score
        timed_out = False
        for move, trial in _neighbors(order, unused, required):
            if deadline is not None and monotonic() >= deadline:
                timed_out = True
                break
            if trial in seen:
                continue
            seen.add(trial)
            schedule = evaluate_route(day, origin, trial, travel, penalty=scoring.penalty)
            if isinstance(schedule, Conflict):
                continue
            score = scoring.score(schedule)
            if score > best_score:
                best_score = score
                best = Improvement(move, schedule, score)

        if best is None:
            break
        improvements.append(best)
        current = best
        if timed_out:
            break

    return SearchResult(greedy, tuple(improvements), len(seen) - 1, timed_out)
