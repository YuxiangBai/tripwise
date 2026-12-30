"""The five styles use the same constraints but value time, money and effort differently."""

from collections.abc import Mapping
from dataclasses import dataclass

from tripwise.feasibility import Schedule
from tripwise.models import must_ids, DayRequest

# Integer units keep comparisons exact. These are starting weights for the demo.
UNITS_PER_STAR = 10_000


@dataclass(frozen=True)
class Weights:
    per_cent: int
    per_minute: int
    per_walking_minute: int
    per_missing_buffer_minute: int = 0


STYLES = {
    "explorer": Weights(1, 25, 10),
    "budget": Weights(10, 35, 10),
    "relaxed": Weights(2, 30, 400, 800),
    "efficient": Weights(1, 400, 0),
    "balanced": Weights(4, 90, 60),
}


@dataclass(frozen=True)
class Scoring:
    day: DayRequest
    ratings: Mapping[str, int]
    style: str | None = "balanced"  # None selects the interest-only baseline.

    def __post_init__(self):
        if self.style is not None and self.style not in STYLES:
            raise ValueError(f"Unknown travel style: {self.style}")
        if any(type(r) is not int or not 0 <= r <= 5 for r in self.ratings.values()):
            raise ValueError("Ratings must be whole numbers from 0 to 5.")

    def penalty(self, schedule: Schedule) -> int:
        """For a fixed order the interest score is constant, so minimize penalties."""
        if self.style is None:
            return 0
        weights = STYLES[self.style]
        # A relaxed traveler prefers to arrive 15 minutes before a booking.
        shortfall = sum(
            max(0, 15 - leg.wait_minutes) for leg in schedule.legs
            if leg.visit == self.day.reservation
        )
        return (
            schedule.total_cents * weights.per_cent
            + (schedule.travel_minutes + schedule.wait_minutes) * weights.per_minute
            + schedule.walking_minutes * weights.per_walking_minute
            + shortfall * weights.per_missing_buffer_minute
        )

    def score(self, schedule: Schedule) -> int:
        stars = sum(
            self.ratings.get(leg.visit.place.category, 0) for leg in schedule.legs
            if leg.visit.place.key not in must_ids(self.day.must_visit) and leg.visit != self.day.reservation
        )
        return stars * UNITS_PER_STAR - self.penalty(schedule)
