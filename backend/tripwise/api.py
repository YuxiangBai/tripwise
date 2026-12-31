"""Local API for one traveler. Run from backend with python3 -m uvicorn tripwise.api:app."""

import os
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from tripwise.feasibility import Conflict
from tripwise.google_routes import check_bookings, route_checks
from tripwise.google_places import resolve_origin
from tripwise.models import MustVisits, must_ids
from tripwise.lab import Scenario, compare
from tripwise.storage import SavedTrip, StaleRevision, get_store
from tripwise.trip import Commitments, PlannedDay, Trip, plan_trip, preview_booking, replacement_options, preview_regeneration, preview_trip_delay

app = FastAPI(title="TripWise", description="One to five days in NYC. Local minutes and US cents.")
CatalogName = Literal["nyc", "midtown"]

Minute = Annotated[int, Field(strict=True, ge=0, le=1440)]
Money = Annotated[int, Field(strict=True, ge=0)]
Style = Literal["balanced", "budget", "efficient", "relaxed", "explorer"]
Mode = Literal["walk", "subway", "taxi", "ferry"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Booking(Input):
    place_id: str
    start_minute: Minute
    end_minute: Minute | None = None
    cost_cents: Money | None = None

    @model_validator(mode="after")
    def check_window(self):
        if self.end_minute is not None and self.end_minute <= self.start_minute:
            raise ValueError("Reservation end time must be after its start time.")
        if self.place_id.startswith("booking:") and self.end_minute is None:
            raise ValueError("Enter an end time for this reservation.")
        if self.cost_cents is not None and not self.place_id.startswith("booking:"):
            raise ValueError("Custom costs apply only to outside reservations.")
        return self


class Preferences(Input):
    origin_id: str | None = None
    catalog: CatalogName = "nyc"
    on: date
    start_minute: Minute
    end_minute: Minute
    budget_cents: Money
    ratings: dict[str, Annotated[int, Field(strict=True, ge=0, le=5)]]
    style: Style = "balanced"
    allowed_modes: set[Mode] = Field(default={"walk", "subway", "taxi"}, min_length=1)
    excluded: set[str] = Field(default_factory=set)

    @model_validator(mode="after")
    def check_inputs(self):
        if self.start_minute >= self.end_minute:
            raise ValueError("Finish time must be after start time.")
        return self


class DayChoices(Input):
    start_location: str | None = Field(default=None, min_length=1)
    finish_override: Minute | None = None
    lunch_minutes: Literal[0, 30, 45, 60] = 0
    must_visit: MustVisits = None
    reservation: Booking | None = None

    reservations: list[Booking] = Field(default_factory=list)

    @property
    def bookings(self):
        return ([self.reservation] if self.reservation else []) + self.reservations

    @model_validator(mode="after")
    def distinct_bookings(self):
        if len({b.place_id for b in self.bookings}) != len(self.bookings):
            raise ValueError("Choose each reservation venue only once per day.")
        return self

    def commitments(self) -> Commitments:
        return Commitments(self.must_visit, finish_override=self.finish_override, lunch_minutes=self.lunch_minutes, additional_reservations=tuple(
            (b.place_id, b.start_minute) for b in self.bookings))


class TripRequest(Preferences):
    flexible_must: tuple[str, ...] = ()
    origin_id: str = Field(min_length=1)
    days: list[DayChoices] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_days(self):
        if self.on > date.max - timedelta(days=len(self.days) - 1):
            raise ValueError("Choose an earlier start date.")
        if any(d.finish_override is not None and d.finish_override <= self.start_minute for d in self.days):
            raise ValueError("Each day must finish after its start time.")
        required = set().union(*(d.commitments().required for d in self.days))
        if set(self.flexible_must).intersection(k for d in self.days for k in must_ids(d.must_visit)):
            raise ValueError("Choose either a specific day or a flexible day for each must-see.")
        required.update(self.flexible_must)
        if required & self.excluded:
            raise ValueError("A must-see or reservation is also on your skip list. Remove it from the skip list or change your selection.")
        if not required and not any(self.ratings.values()):
            raise ValueError("Choose at least one interest or required place.")
        return self


class PlanRequest(Preferences, DayChoices):
    """Original single-day API contract."""

    @model_validator(mode="after")
    def check_day(self):
        self.as_trip()
        return self

    def as_trip(self) -> TripRequest:
        return TripRequest(**self.model_dump(exclude={"must_visit", "reservation", "reservations", "origin_id", "start_location", "finish_override", "lunch_minutes"}),
                           origin_id=self.origin_id if self.origin_id is not None else "grand-central",
                           days=[DayChoices(start_location=self.start_location, finish_override=self.finish_override, lunch_minutes=self.lunch_minutes, must_visit=self.must_visit, reservation=self.reservation, reservations=self.reservations)])


class Delay(Input):
    completed: Annotated[int, Field(strict=True, ge=0)]
    delay_minutes: Minute
    spent_cents: Money | None = None


class BookingWindow(Input):
    place_id: str
    start_minute: Minute
    end_minute: Minute


class Regeneration(Input):
    skip: frozenset[str] | None = None


class Stop(BaseModel):
    place_id: str
    name: str
    mode: Mode
    via: str = ""
    travel_minutes: int
    travel_source: str = "local"
    fare_cents: int
    admission_cents: int
    arrival_minute: int
    start_minute: int
    end_minute: int


class DayResponse(BaseModel):
    lunch: tuple[int, int] | None = None
    reservation: Booking | None
    reservations: list[Booking]
    on: date
    skipped: list[str]
    route_omissions: list[str]
    spent_cents: int
    reserved_cents: int
    resume_minute: int | None
    stops: list[Stop]
    completed: int
    total_cents: int
    travel_minutes: int
    walking_minutes: int
    wait_minutes: int


class Itinerary(DayResponse):
    id: str


class TripResponse(BaseModel):
    id: str
    days: list[DayResponse]
    total_cents: int
    spent_cents: int
    pending_cents: int
    remaining_cents: int


class SaveRequest(Input):
    plan_id: str
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    selected_day: Annotated[int, Field(strict=True, ge=1, le=5)] = 1


class UpdateRequest(SaveRequest):
    revision: Annotated[int, Field(strict=True, ge=1)]


class OpenTrip(BaseModel):
    saved: SavedTrip
    plan: TripResponse
    settings: dict
    catalogs: list[dict]


class Progress(BaseModel):
    method: str
    reasons: list[str]
    resume_minute: int
    spent_cents: int


class ReplanResponse(Progress):
    preview: Itinerary


class TripPreview(Progress):
    preview: TripResponse


# Each ID identifies a complete trip so previews cannot mix incompatible days.


def describe(day: PlannedDay) -> DayResponse:
    schedule = day.schedule
    stops = []
    for leg in schedule.legs:
        visit = leg.visit
        stops.append(Stop(
            place_id=visit.place.key, name=visit.place.name, mode=leg.travel.mode, via=leg.travel.via,
            travel_minutes=leg.travel.minutes, travel_source=leg.travel.source, fare_cents=leg.travel.fare_cents,
            admission_cents=visit.place.admission_cents, arrival_minute=leg.arrival_minute,
            start_minute=visit.start_minute, end_minute=visit.end_minute,
        ))
    lunch_wait = sum(max(0, min(leg.visit.start_minute, day.request.lunch[1]) - max(leg.arrival_minute, day.request.lunch[0]))
                     for leg in schedule.legs) if day.request.lunch else 0
    return DayResponse(
        lunch=day.request.lunch,
        reservation=booking_settings(day.request.bookings[0]) if day.request.bookings else None,
        reservations=[booking_settings(b) for b in day.request.bookings],
        route_omissions=list(day.route_omissions), on=day.on, skipped=sorted(day.skipped), stops=stops, completed=day.completed, spent_cents=day.spent_cents,
        reserved_cents=day.reserved_cents, resume_minute=day.resume_minute,
        total_cents=schedule.total_cents, travel_minutes=schedule.travel_minutes,
        walking_minutes=schedule.walking_minutes, wait_minutes=schedule.wait_minutes - lunch_wait,
    )


def remember(trip: Trip, catalog_id: int) -> TripResponse:
    key = get_store().remember_plan(trip, catalog_id)
    return TripResponse(
        id=key, days=[describe(d) for d in trip.days], total_cents=trip.total_cents,
        spent_cents=trip.spent_cents, pending_cents=trip.total_cents - trip.spent_cents,
        remaining_cents=trip.budget_cents - trip.total_cents,
    )


def conflict(error: Conflict):
    raise HTTPException(409, detail={"place": error.place_name, "reasons": error.reasons})


@app.get("/api/lab")
def algorithm_lab(
    scenario: Scenario = "puzzle", style: Style = "balanced",
    limit_ms: Annotated[int, Query(ge=0, le=2000)] = 500,
):
    """Time each solver on one fixed example. Each exact search gets its own limit."""
    return compare(scenario, style, limit_ms)


def catalog_provider(store, version, ferry, origin_id):
    provider = store.provider(version, ferry)
    provider.origin = location_for(provider, origin_id)
    return provider


def location_for(provider, origin_id):
    if origin_id and origin_id.startswith("google:"):
        return resolve_origin(origin_id)
    elif origin_id is not None:
        origin = next((p for p in provider.starting_points if p["id"] == origin_id), None)
        if origin is None:
            raise HTTPException(422, "Choose a starting point from the NYC list, or search for an address.")
        return origin
    return provider.origin


@app.get("/api/reservation-location")
def reservation_location(place_id: str):
    if not place_id.startswith("booking:google:"):
        raise HTTPException(422, "Choose a reservation location from Google Maps.")
    location = resolve_origin(place_id.removeprefix("booking:"))
    return {**location, "id": place_id, "category": "reservation", "available": True,
            "hours": "00:00-24:00", "admission_cents": 0, "minutes": 60}


def apply_booking(provider, on, booking):
    if booking is None:
        return
    if booking.place_id.startswith("booking:"):
        row = reservation_location(booking.place_id)
        row["admission_cents"] = booking.cost_cents or 0
        provider.booked_places.setdefault(on, []).append(row)
    if booking.end_minute is not None:
        provider.booked_durations.setdefault(on, {})[booking.place_id] = booking.end_minute - booking.start_minute


def saved_provider(store, version, trip):
    provider = catalog_provider(store, version, "ferry" in trip.days[0].request.allowed_modes, trip.origin_id)
    for day in trip.days:
        if day.origin_override:
            provider.daily_origins[day.on] = location_for(provider, day.origin_override)
        for fixed in day.request.bookings:
            apply_booking(provider, day.on, Booking(**booking_settings(fixed)))
    return provider


@app.get("/api/places")
def places_for_day(on: date, catalog: CatalogName = "nyc", ferry: bool = False, origin_id: str | None = None):
    store = get_store()
    version = store.sample_id if catalog == "midtown" else store.catalog_id
    return catalog_provider(store, version, ferry, origin_id).for_day(on)


@app.post("/api/trips", status_code=201)
def create_trip(request: TripRequest) -> TripResponse:
    store = get_store()
    version = store.sample_id if request.catalog == "midtown" else store.catalog_id
    provider = catalog_provider(store, version, "ferry" in request.allowed_modes, request.origin_id)
    rows = {p["id"]: p for p in provider.for_day(request.on)["places"]}
    if request.ratings.keys() - {p["category"] for p in rows.values()}:
        raise HTTPException(422, "One of your interests is unavailable. Choose your interests again in Preferences.")
    if (request.excluded | set(request.flexible_must)) - rows.keys():
        raise HTTPException(422, "A selected place is no longer in the list. Open Places and choose it again.")
    available = set()
    for offset, day in enumerate(request.days):
        on = request.on + timedelta(days=offset)
        if day.start_location:
            provider.daily_origins[on] = location_for(provider, day.start_location)
        for booking in day.bookings:
            apply_booking(provider, on, booking)
        daily_rows = {p["id"]: p for p in provider.for_day(on)["places"]}
        available.update(k for k, p in daily_rows.items() if p["available"])
        for key in day.commitments().required:
            if key not in daily_rows:
                raise HTTPException(422, "A selected place is no longer in the list. Open Places and choose it again.")
            if daily_rows[key].get("browse_only"):
                conflict(Conflict(f"Day {offset + 1} · {daily_rows[key]['name']}", ("Available to browse only. Choose another stop for your itinerary. " + daily_rows[key]["note"],)))
            if not daily_rows[key]["hours"]:
                conflict(Conflict(f"Day {offset + 1} · {daily_rows[key]['name']}",
                                  ("This place is closed on this date. Choose another day or remove it from this day’s stops.",)))
    for key in request.flexible_must:
        if key not in available:
            conflict(Conflict(rows[key]["name"], ("Unavailable on every trip date with the selected travel modes.",)))
    result = plan_trip(
        request.on, [d.commitments() for d in request.days],
        start_minute=request.start_minute, end_minute=request.end_minute,
        budget_cents=request.budget_cents, ratings=request.ratings, style=request.style,
        allowed_modes=frozenset(request.allowed_modes), excluded=frozenset(request.excluded),
        load=provider.load, flexible_must=request.flexible_must,
    )
    if isinstance(result, Conflict):
        conflict(result)
    if len(result.days) == 1 and not result.days[0].schedule.legs:
        conflict(Conflict("No visits fit", ("Try more time, a higher budget or different interests.",)))
    result = check_bookings(result, range(len(result.days)), provider, os.getenv("TRIPWISE_GOOGLE_MAPS_KEY"))
    if isinstance(result, Conflict):
        conflict(result)
    days = tuple(replace(day, origin_override=choices.start_location) for day, choices in zip(result.days, request.days))
    return remember(replace(result, days=days, origin_id=request.origin_id), version)


def lookup(trip_id: str) -> tuple[Trip, int]:
    prior = get_store().lookup_plan(trip_id)
    if prior is None:
        raise HTTPException(404, "Plan expired. Reopen it from My trips or generate a new itinerary.")
    return prior


def preview(snapshot: tuple[Trip, int], day_number: int, change_request: Delay | Regeneration | BookingWindow) -> TripPreview:
    prior, catalog_id = snapshot
    provider = saved_provider(get_store(), catalog_id, prior)
    load = provider.load
    try:
        if isinstance(change_request, BookingWindow):
            result = preview_booking(prior, day_number - 1, change_request.place_id, change_request.start_minute,
                                     change_request.end_minute, load=load)
        elif isinstance(change_request, Regeneration):
            result = preview_regeneration(prior, day_number - 1, skip=change_request.skip, load=load)
        else:
            result = preview_trip_delay(prior, day_number - 1, **change_request.model_dump(), load=load)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if isinstance(result, Conflict):
        conflict(result)
    updated, change = result
    updated = check_bookings(updated, [day_number - 1], provider, os.getenv("TRIPWISE_GOOGLE_MAPS_KEY"))
    if isinstance(updated, Conflict):
        conflict(updated)
    return TripPreview(
        preview=remember(updated, catalog_id), method=change.method, resume_minute=change.resume_minute,
        spent_cents=change.spent_cents,
        reasons=list(change.original_conflict.reasons) if change.original_conflict else [],
    )


@app.get("/api/trips/{trip_id}/days/{day_number}/replacements")
def replacements(trip_id: str, day_number: int, place_id: str) -> list[TripPreview]:
    prior, version = lookup(trip_id)
    provider = saved_provider(get_store(), version, prior)
    index = day_number - 1
    try:
        options = replacement_options(prior, index, place_id, provider.load)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    previews = []
    if not options:
        return previews
    original = prior.days[index]
    position = next(i for i, leg in enumerate(original.schedule.legs) if leg.visit.place.key == place_id)
    key = os.getenv("TRIPWISE_GOOGLE_MAPS_KEY")
    with route_checks(key) as checks:
        for option in options:
            checked = check_bookings(option, [index], provider, key, checks=checks)
            if isinstance(checked, Conflict) or checked.days[index].scheduled != option.days[index].scheduled:
                continue
            day = checked.days[index]
            if day.schedule.legs[:position] != original.schedule.legs[:position]:
                continue
            previews.append(TripPreview(preview=remember(checked, version), method="replace", reasons=[],
                                        resume_minute=day.resume_minute or day.request.start_minute,
                                        spent_cents=day.spent_cents))
            if len(previews) == 3:
                break
    return previews


@app.post("/api/trips/{trip_id}/days/{day_number}/replan")
def preview_day(trip_id: str, day_number: int, delay: Delay) -> TripPreview:
    """Day numbers start at 1. Spending is cumulative for that day only."""
    return preview(lookup(trip_id), day_number, delay)


@app.post("/api/trips/{trip_id}/days/{day_number}/booking")
def preview_stop_booking(trip_id: str, day_number: int, booking: BookingWindow) -> TripPreview:
    return preview(lookup(trip_id), day_number, booking)


@app.post("/api/trips/{trip_id}/days/{day_number}/regenerate")
def regenerate_day(trip_id: str, day_number: int, changes: Regeneration = Regeneration()) -> TripPreview:
    """Preview a different day. Omit skip to retain previous skips, or send the desired list."""
    return preview(lookup(trip_id), day_number, changes)


@app.post("/api/plans", status_code=201)
def create_plan(request: PlanRequest) -> Itinerary:
    trip = create_trip(request.as_trip())
    return Itinerary(id=trip.id, **trip.days[0].model_dump())


@app.post("/api/plans/{plan_id}/replan")
def preview_delay(plan_id: str, delay: Delay) -> ReplanResponse:
    prior = lookup(plan_id)
    if len(prior[0].days) != 1:
        raise HTTPException(422, "Choose a day using the trip endpoint.")
    reply = preview(prior, 1, delay)
    day = Itinerary(id=reply.preview.id, **reply.preview.days[0].model_dump())
    return ReplanResponse(preview=day, **reply.model_dump(exclude={"preview"}))


@contextmanager
def saved_errors(*, deleting=False):
    try:
        yield
    except KeyError as exc:
        raise HTTPException(404, "This saved trip is no longer available. Open My trips to see the latest list.") from exc
    except StaleRevision as exc:
        message = ("This trip changed in another window. Refresh My trips and review the latest version before deleting it."
                   if deleting else "This trip changed in another window. Reopen it or save a copy.")
        raise HTTPException(409, message) from exc


def save_snapshot(request: SaveRequest, key: str | None = None) -> SavedTrip:
    # Accept only the ID of an existing server plan, never browser-supplied costs or stops.
    trip, catalog_id = lookup(request.plan_id)
    revision = request.revision if isinstance(request, UpdateRequest) else None
    with saved_errors():
        try:
            return get_store().save(trip, catalog_id, request.name, request.selected_day,
                                    key=key, revision=revision)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


@app.post("/api/saved-trips", status_code=201)
def save_trip(request: SaveRequest) -> SavedTrip:
    return save_snapshot(request)


@app.get("/api/saved-trips")
def list_saved() -> list[SavedTrip]:
    return get_store().list_trips()


def booking_settings(fixed):
    booking = {"place_id": fixed.place.key, "start_minute": fixed.start_minute, "end_minute": fixed.end_minute}
    if fixed.place.key.startswith("booking:"):
        booking["cost_cents"] = fixed.place.admission_cents
    return booking


def restore_settings(trip: Trip) -> dict:
    """Recover editable inputs, excluding temporary restrictions from other dates."""
    first = trip.days[0]
    days = []
    for day in trip.days:
        bookings = [booking_settings(b) for b in day.request.bookings]
        fields = {"reservations": bookings} if len(bookings) > 1 else {"reservation": next(iter(bookings), None)}
        if day.origin_override:
            fields["start_location"] = day.origin_override
        if trip.default_end and day.request.end_minute != trip.default_end:
            fields["finish_override"] = day.request.end_minute
        if day.request.lunch:
            fields["lunch_minutes"] = day.request.lunch[1] - day.request.lunch[0]
        pins = day.request.must_visit
        if trip.flexible_must:
            pins = [k for k in must_ids(pins) if k not in trip.flexible_must]
        days.append({"must_visit": pins, **fields})
    return dict(on=first.on.isoformat(), start_minute=first.request.start_minute,
                end_minute=trip.default_end or first.request.end_minute, budget_cents=trip.budget_cents,
                allowed_modes=sorted(first.request.allowed_modes), excluded=sorted(trip.excluded),
                ratings=trip.ratings, style=trip.style, days=days,
                **({"flexible_must": trip.flexible_must} if trip.flexible_must else {}),
                **({"origin_id": trip.origin_id} if trip.origin_id else {}))


@app.get("/api/saved-trips/{key}")
def open_saved(key: str) -> OpenTrip:
    store = get_store()
    with saved_errors():
        saved, trip, catalog_id = store.open_trip(key)
    return OpenTrip(saved=saved, plan=remember(trip, catalog_id), settings=restore_settings(trip),
                    catalogs=display_catalogs(store, trip, catalog_id))


@app.get("/api/trips/{trip_id}/catalogs")
def working_catalogs(trip_id: str):
    trip, version = lookup(trip_id)
    return display_catalogs(get_store(), trip, version)


def display_catalogs(store, trip, catalog_id):
    try:
        provider = saved_provider(store, catalog_id, trip)
        catalogs = [provider.for_day(day.on) for day in trip.days]
    except HTTPException as exc:
        if exc.status_code not in (422, 503):
            raise
        # The saved schedule can be displayed without resolving any coordinates.
        # Never feed this display-only catalog to a routing calculation.
        google_start = (trip.origin_id or "").startswith("google:")
        provider = catalog_provider(store, catalog_id, "ferry" in trip.days[0].request.allowed_modes,
                                    None if google_start else trip.origin_id)
        catalogs = []
        for day in trip.days:
            data = provider.for_day(day.on)
            start_id = day.origin_override or trip.origin_id
            if start_id and not start_id.startswith("google:"):
                provider.daily_origins[day.on] = location_for(provider, start_id)
                data = provider.for_day(day.on)
            elif start_id:
                data["origin"] = {"id": start_id, "name": "Saved Google starting point"}
            for booking in day.request.bookings:
                place = booking.place
                if place.key.startswith("booking:"):
                    data["places"].append({"id": place.key, "name": place.name,
                                           "admission_cents": place.admission_cents, "minutes": place.duration_minutes})
            data["locations_unavailable"] = True
            catalogs.append(data)
    return catalogs


@app.put("/api/saved-trips/{key}")
def update_saved(key: str, request: UpdateRequest) -> SavedTrip:
    return save_snapshot(request, key)


@app.delete("/api/saved-trips/{key}", status_code=204)
def delete_saved(key: str, revision: int):
    with saved_errors(deleting=True):
        get_store().delete(key, revision)
