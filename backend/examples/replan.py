"""Run from backend with python3 -m examples.replan --delay 45."""

from argparse import ArgumentParser
from dataclasses import replace
from itertools import permutations

from examples.check_route import BOOKING, WALK
from examples.lunch_delay import DAY, GALLERY, LUNCH, RESERVATION_MINUTE, clock
from tripwise.feasibility import Conflict, Schedule, evaluate_route
from tripwise.models import Place, Visit
from tripwise.replan import replan_after_delay


def lunch_demo(delay: int, *, short_stop: bool = False, mandatory: bool = False):
    # Start ten minutes before lunch. The gallery closes before the tour ends.
    lunch = replace(LUNCH.place, admission_cents=1500)
    gallery = replace(GALLERY, closes_minute=15 * 60, category="art")
    day = replace(DAY, start_minute=LUNCH.start_minute - WALK.minutes,
                  must_visit=gallery.key if mandatory else None,
                  reservation=Visit(BOOKING, RESERVATION_MINUTE))
    stops = [lunch, gallery, BOOKING]
    places = {p.key: p for p in stops}
    if short_stop:
        park = Place("Sculpture garden", 20, 0, category="nature")
        places[park.key] = park
    origin = "Hotel"
    travel = {pair: [WALK] for pair in permutations([origin, *places], 2)}
    original = evaluate_route(day, origin, stops, travel)
    assert isinstance(original, Schedule)
    return replan_after_delay(day, origin, places, travel, {"art": 5, "nature": 3},
                              original, completed=1, delay_minutes=delay)


def main():
    parser = ArgumentParser(description="Preview a delay after lunch.")
    parser.add_argument("--delay", type=int, default=45, help="Minutes late leaving lunch")
    parser.add_argument("--short-stop", action="store_true", help="Offer a 20-minute alternative")
    parser.add_argument("--mandatory", action="store_true", help="Require the gallery visit")
    args = parser.parse_args()
    preview = lunch_demo(args.delay, short_stop=args.short_stop, mandatory=args.mandatory)
    if isinstance(preview, Conflict):
        print("Commitments conflict. Original plan preserved.")
        print(preview.place_name, *preview.reasons, sep="\n")
        return

    print(f"Leaving lunch at {clock(preview.resume_minute)}. "
          f"${preview.spent_cents / 100:.2f} already spent.")
    if preview.original_conflict:
        print("Original route:", *preview.original_conflict.reasons)
    print(f"Decision: {preview.method}")
    for label, schedule in [("Original", preview.original), ("Preview", preview.updated)]:
        print(f"\n{label} | ${schedule.total_cents / 100:.2f} total")
        for i, leg in enumerate(schedule.legs):
            visit = leg.visit
            status = " (completed)" if i < preview.completed else ""
            print(f"  {clock(visit.start_minute)}–{clock(visit.end_minute)} {visit.place.name}{status}")


if __name__ == "__main__":
    main()
