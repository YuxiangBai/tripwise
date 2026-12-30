"""Repeatable, read-only comparisons using the planner's own scoring rules."""

from datetime import date
from itertools import permutations
from time import perf_counter_ns
from typing import Literal

from tripwise.catalog import load_midtown
from tripwise.exact import ExactResult, solve_exact
from tripwise.feasibility import Conflict
from tripwise.greedy import plan_day
from tripwise.local_search import optimize_day
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.scoring import UNITS_PER_STAR

Scenario = Literal["puzzle", "midtown", "full-day"]


def _example(scenario: Scenario):
    if scenario == "puzzle":
        places = {p.key: p for p in (
            Place("Gallery", 35, 0, category="art"),
            Place("Garden", 30, 0, category="nature"),
            Place("Library", 30, 0, category="history"),
        )}
        travel = {pair: [TravelOption("walk", 0)] for pair in permutations(["start", *places], 2)}
        return DayRequest(540, 600, 0), "start", places, travel, dict(art=5, nature=4, history=4)

    origin, places, travel = load_midtown(date(2027, 1, 14))
    ratings = dict(museums=5, nature=4, history=4, architecture=3,
                   landmarks=3, food=3, entertainment=2, shopping=1)
    booking = Visit(places["moma"], 900)
    if scenario == "midtown":
        keys = ("bryant", "market", "morgan", "moma", "st-patrick", "times-square")
        places = {key: places[key] for key in keys}
        day = DayRequest(690, 1020, 6500, reservation=booking)
    else:
        day = DayRequest(540, 1080, 12000, must_visit="bryant", reservation=booking)
    return day, origin, places, travel, ratings


def gap_percent(score: int | None, optimum: int | None) -> float | None:
    if score is None or optimum is None or optimum <= 0:
        return None
    return (optimum - score) * 100 / optimum


def compare(scenario: Scenario, style: str, limit_ms: int) -> dict:
    args = _example(scenario)
    scoring_style = None if scenario == "puzzle" else style
    results = []
    for name, solver, options in (
        ("Greedy", plan_day, {}),
        ("Greedy + local search", optimize_day, {}),
        ("Backtracking", solve_exact, {"time_limit": limit_ms / 1000}),
        ("Branch and bound", solve_exact, {"time_limit": limit_ms / 1000, "prune": True}),
    ):
        start = perf_counter_ns()
        result = solver(*args, style=scoring_style, **options)
        elapsed = (perf_counter_ns() - start) / 1_000_000
        if isinstance(result, Conflict):
            raise RuntimeError("Lab examples must have feasible commitments.")
        results.append((name, result, elapsed))

    proven = {r.score for _, r, _ in results if isinstance(r, ExactResult) and r.optimal}
    if len(proven) > 1:
        raise RuntimeError("The exact solvers disagree on the best score.")
    optimum = next(iter(proven), None)
    rows = []
    for name, result, elapsed in results:
        schedule = result.schedule
        status = "heuristic"
        if isinstance(result, ExactResult):
            status = "timed_out" if result.timed_out else "optimal" if result.optimal else "infeasible"
        rows.append({
            "name": name, "status": status, "runtime_ms": elapsed,
            "score": result.score / UNITS_PER_STAR if result.score is not None else None,
            "gap_percent": None if status == "timed_out" else gap_percent(result.score, optimum),
            "travel_minutes": schedule.travel_minutes if schedule else None,
            "total_cents": schedule.total_cents if schedule else None,
            "explored": result.explored if isinstance(result, ExactResult) else None,
            "pruned": result.pruned if isinstance(result, ExactResult) else None,
            "route": [
                {"name": leg.visit.place.name, "mode": leg.travel.mode,
                 "start_minute": leg.visit.start_minute, "end_minute": leg.visit.end_minute}
                for leg in schedule.legs
            ] if schedule else [],
        })
    return {"optimum": optimum / UNITS_PER_STAR if optimum is not None else None, "rows": rows}
