"""Compare policies on the same prepared city catalog. Run from backend."""
import json
from datetime import date
from statistics import median
from time import perf_counter

from tripwise.catalog import CATALOG, LocalProvider
from tripwise.exact import solve_exact
from tripwise.local_search import day_candidates, interactive_day, optimize_day
from tripwise.models import DayRequest, Visit
from tripwise.scoring import UNITS_PER_STAR


def run():
    origin, city, travel = LocalProvider(json.loads(CATALOG.read_text())).load(date(2027, 1, 14))
    ratings = dict(museums=5, nature=4, history=4, architecture=3, landmarks=3,
                   food=3, entertainment=2, shopping=1)
    tiny = {k: city[k] for k in ('market', 'bryant', 'nypl', 'moma', 'morgan', 'flatiron',
                                  'apollo', 'chrysler', 'rockefeller', 'broadway', 'charging-bull', 'battery')}
    cases = [
        ("12 stops, morning", tiny, DayRequest(600, 780, 4000, stop_limit=3), "balanced"),
        ("12 stops, booking", tiny, DayRequest(600, 840, 5500, reservation=Visit(city["moma"], 720),
                                               stop_limit=3), "budget"),
        ("City full day", city, DayRequest(540, 1080, 12000), "balanced"),
        ("City lunch break", city, DayRequest(660, 780, 3000), "balanced"),
        ("City afternoon", city, DayRequest(720, 900, 4500, must_visit="bryant"), "budget"),
    ]
    for name, places, day, style in cases:
        print(name, len(places), "available", flush=True)
        if places is tiny:
            exact = solve_exact(day, origin, places, travel, ratings, style=style, prune=True)
            assert exact.optimal
            print("  proven optimum", exact.score / UNITS_PER_STAR)
        for policy in ("fixed", "+4", "+8", "unrestricted"):
            if name == "City full day" and policy == "unrestricted":
                continue  # The uncapped full-day search is unsuitable for a quick benchmark.
            times = []
            scores = []
            for _ in range(3):
                start = perf_counter()
                pool = day_candidates(day, origin, places, travel, ratings) if policy == "fixed" else places
                if policy.startswith("+"):
                    result = interactive_day(day, origin, places, travel, ratings, style=style, expansion=int(policy))
                else:
                    result = optimize_day(day, origin, pool, travel, ratings, style=style)
                scores.append(result.score / UNITS_PER_STAR)
                times.append(1000 * (perf_counter() - start))
            print(f"  {policy:14} {median(scores):8.4f} points  {median(times):8.1f} ms", flush=True)


if __name__ == "__main__":
    run()
