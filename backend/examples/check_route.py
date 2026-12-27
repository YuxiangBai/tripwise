"""Run from backend with python3 -m examples.check_route."""

from dataclasses import replace

from examples.lunch_delay import DAY, GALLERY, LUNCH, RESERVATION_MINUTE, WALK_MINUTES, clock
from tripwise.feasibility import Conflict, Schedule, evaluate_route
from tripwise.models import Place, TravelOption, Visit


BOOKING = Place("Reserved tour", duration_minutes=60, admission_cents=2500)
WALK = TravelOption("walk", WALK_MINUTES)
TRAVEL = {
    (LUNCH.place.name, GALLERY.name): [WALK],
    (GALLERY.name, BOOKING.name): [WALK],
    (LUNCH.place.name, BOOKING.name): [WALK],
}


def check_afternoon(delay_minutes: int, *, include_gallery: bool) -> Schedule | Conflict:
    # Lunch is over. Only evaluate the remaining part of the day.
    afternoon = replace(
        DAY,
        start_minute=LUNCH.end_minute + delay_minutes,
        allowed_modes=frozenset({"walk"}),
        reservation=Visit(BOOKING, RESERVATION_MINUTE),
    )
    stops = [GALLERY, BOOKING] if include_gallery else [BOOKING]
    return evaluate_route(afternoon, LUNCH.place.name, stops, TRAVEL)


if __name__ == "__main__":
    for delay, gallery in [(0, True), (45, True), (45, False)]:
        print(f"\n{delay} min delay, {'via gallery' if gallery else 'direct'}")
        result = check_afternoon(delay, include_gallery=gallery)
        if isinstance(result, Conflict):
            print(f"  {result.place_name} — {' '.join(result.reasons)}")
            continue

        for leg in result.legs:
            visit = leg.visit
            print(f"  {clock(leg.arrival_minute)} arrive, wait {leg.wait_minutes} min, "
                  f"{clock(visit.start_minute)}–{clock(visit.end_minute)} {visit.place.name}")
        print(f"  {result.travel_minutes} min travel, ${result.total_cents / 100:.2f} total")
