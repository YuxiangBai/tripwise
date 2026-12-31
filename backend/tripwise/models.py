"""One day in local NYC time. Clock times are minutes since midnight."""

from dataclasses import dataclass

MODES = frozenset({"walk", "subway", "taxi"})


MustVisits = str | tuple[str, ...] | None


def must_ids(value: MustVisits) -> tuple[str, ...]:
    """Older saved trips have one string or null in this field."""
    if isinstance(value, str):
        return (value,)
    return tuple(dict.fromkeys(value or ()))


@dataclass(frozen=True)
class Place:
    name: str
    duration_minutes: int
    admission_cents: int
    opens_minute: int = 0
    closes_minute: int = 24 * 60
    category: str = "other"
    place_id: str = ""

    @property
    def key(self) -> str:
        """The catalog uses stable IDs. Hand-written examples can still use names."""
        return self.place_id or self.name

    def __post_init__(self):
        if self.duration_minutes <= 0 or self.admission_cents < 0:
            raise ValueError("Visit duration must be positive and admission nonnegative.")
        if not 0 <= self.opens_minute < self.closes_minute <= 24 * 60:
            raise ValueError("Opening hours must fit within one day.")


@dataclass(frozen=True)
class TravelOption:
    mode: str
    minutes: int
    fare_cents: int = 0
    access_walk_minutes: int = 0
    via: str = ""
    source: str = "local"

    @property
    def walking_minutes(self) -> int:
        return self.minutes if self.mode == "walk" else self.access_walk_minutes

    def __post_init__(self):
        if self.mode not in MODES | {"ferry"} or self.minutes < 0 or self.fare_cents < 0:
            raise ValueError("Check the travel mode, duration and fare.")
        if not 0 <= self.access_walk_minutes <= self.minutes:
            raise ValueError("Access walks are included in door-to-door travel time.")


@dataclass(frozen=True)
class Visit:
    place: Place
    start_minute: int

    @property
    def end_minute(self) -> int:
        return self.start_minute + self.place.duration_minutes


@dataclass(frozen=True)
class DayRequest:
    start_minute: int
    end_minute: int
    budget_cents: int
    allowed_modes: frozenset[str] = MODES
    must_visit: MustVisits = None
    excluded: frozenset[str] = frozenset()
    reservation: Visit | None = None
    stop_limit: int | None = None
    additional_reservations: tuple[Visit, ...] = ()

    lunch: tuple[int, int] | None = None

    @property
    def bookings(self) -> tuple[Visit, ...]:
        fixed = (self.reservation,) if self.reservation else ()
        return tuple(sorted(fixed + self.additional_reservations, key=lambda visit: visit.start_minute))

    def __post_init__(self):
        if self.stop_limit is not None and self.stop_limit < 0:
            raise ValueError("Visit limit cannot be negative.")
        if not 0 <= self.start_minute <= self.end_minute <= 24 * 60:
            raise ValueError("The request must fit within one day.")
        if self.budget_cents < 0 or not self.allowed_modes <= (MODES | {"ferry"}):
            raise ValueError("Check the budget and allowed modes.")
