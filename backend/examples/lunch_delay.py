"""A hand-checkable schedule. Run from backend with python3 -m examples.lunch_delay."""

from tripwise.models import DayRequest, Place, Visit


DAY = DayRequest(start_minute=9 * 60, end_minute=18 * 60, budget_cents=12_000)
LUNCH = Visit(Place("Lunch", duration_minutes=60, admission_cents=0), start_minute=12 * 60)
GALLERY = Place("Gallery", duration_minutes=60, admission_cents=0)
RESERVATION_MINUTE = 15 * 60
WALK_MINUTES = 10  # Each walk in this example takes ten minutes.


def arrival_minute(delay_minutes: int, *, include_gallery: bool) -> int:
    """When would we reach the reservation after lunch?"""
    departure = LUNCH.end_minute + delay_minutes
    if include_gallery:
        gallery = Visit(GALLERY, start_minute=departure + WALK_MINUTES)
        departure = gallery.end_minute
    return departure + WALK_MINUTES


def clock(minute: int) -> str:
    hours, minutes = divmod(minute, 60)
    return f"{hours:02d}:{minutes:02d}"


if __name__ == "__main__":
    print(f"Day: {clock(DAY.start_minute)}–{clock(DAY.end_minute)}, "
          f"budget ${DAY.budget_cents / 100:.2f}")
    print(f"Lunch ends at {clock(LUNCH.end_minute)}. Reservation at {clock(RESERVATION_MINUTE)}.")
    for delay, include_gallery in [(0, True), (45, True), (45, False)]:
        arrival = arrival_minute(delay, include_gallery=include_gallery)
        route = "via gallery" if include_gallery else "direct"
        spare = RESERVATION_MINUTE - arrival
        if spare > 0:
            timing = f"{spare} min early"
        elif spare < 0:
            timing = f"{-spare} min late"
        else:
            timing = "on time"
        print(f"{delay:2} min delay, {route:11} -> {clock(arrival)} ({timing})")
