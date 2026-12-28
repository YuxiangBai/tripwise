"""From backend, run python3 -m examples.plan_day --style relaxed"""

from argparse import ArgumentParser
from datetime import date

from examples.lunch_delay import clock
from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict, Schedule
from tripwise.greedy import plan_day
from tripwise.local_search import SearchResult, optimize_day
from tripwise.models import DayRequest, Visit
from tripwise.scoring import STYLES, UNITS_PER_STAR


def print_summary(label: str, schedule: Schedule, score: int):
    print(f"  {label:10} {score / UNITS_PER_STAR:7.3f} pts | {len(schedule.legs)} stops"
          f" | ${schedule.total_cents / 100:6.2f} | {schedule.travel_minutes:3}m travel"
          f" ({schedule.walking_minutes:3}m walking) | {schedule.wait_minutes:2}m wait")


def print_edits(result: SearchResult):
    print("\nLocal search (stop IDs in visit order)")
    print("  Greedy:", " → ".join(leg.visit.place.key for leg in result.greedy.schedule.legs))
    previous = result.greedy.score
    for step in result.improvements:
        gain = (step.score - previous) / UNITS_PER_STAR
        print(f"  {step.move} ({gain:+.3f}):", " → ".join(leg.visit.place.key for leg in step.schedule.legs))
        previous = step.score
    if not result.improvements:
        print("  No improving edit found.")


def main():
    parser = ArgumentParser(description="Plan a sample Thursday in Midtown Manhattan.")
    parser.add_argument("--style", choices=[*STYLES, "baseline", "all"], default="balanced")
    parser.add_argument("--compare", action="store_true",
                        help="Show greedy and local search side by side")
    args = parser.parse_args()

    on = date(2027, 1, 14)
    origin, places, travel = load_midtown(on)
    day = DayRequest(9 * 60, 18 * 60, 12_000, must_visit="bryant",
                     reservation=Visit(places["moma"], 15 * 60))
    ratings = {
        "museums": 5, "nature": 4, "history": 4, "architecture": 3,
        "landmarks": 3, "food": 3, "entertainment": 2, "shopping": 1,
    }
    print(f"{on} | Grand Central at 09:00 | Finish by 18:00 | $120 budget")
    print("Must visit Bryant Park and start MoMA at 15:00. Travel and costs are estimates.")
    planner = optimize_day if args.compare else plan_day
    for style in (STYLES if args.style == "all" else [args.style]):
        result = planner(day, origin, places, travel, ratings,
                         style=None if style == "baseline" else style)
        if isinstance(result, Conflict):
            print(result.place_name, *result.reasons)
            continue
        schedule = result.schedule
        if isinstance(result, SearchResult):
            greedy = result.greedy
            print(f"\n{style.title()} | {result.evaluated} orders checked, "
                  f"{len(result.improvements)} edits accepted")
            print_summary("Greedy", greedy.schedule, greedy.score)
            print_summary("Local", schedule, result.score)
        else:
            greedy = result
            print_summary(style.title(), schedule, result.score)
        if args.style == "all":
            continue
        print("\nGreedy decisions (gain in star equivalents, extra time at end of day)")
        for step in greedy.insertions:
            print(f"  Insert {step.place.name} at #{step.position + 1}"
                  f"  {step.score_gain / UNITS_PER_STAR:+.2f} stars, {step.added_minutes:+d} min")
        if isinstance(result, SearchResult):
            print_edits(result)

        print("\nFinal timeline")
        for leg in schedule.legs:
            visit = leg.visit
            print(f"  {leg.travel.mode:6} {leg.travel.minutes:2}m + wait {leg.wait_minutes:2}m"
                  f"  {clock(visit.start_minute)}–{clock(visit.end_minute)}  {visit.place.name}")


if __name__ == "__main__":
    main()
