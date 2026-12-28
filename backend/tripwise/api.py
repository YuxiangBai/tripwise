"""Local API for one traveler. Run from backend with python3 -m uvicorn tripwise.api:app."""

import json
from collections import OrderedDict
from datetime import date, timedelta
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tripwise.catalog import CATALOG, load_midtown
from tripwise.feasibility import Conflict
from tripwise.trip import Commitments, PlannedDay, Trip, plan_trip, preview_trip_delay

app = FastAPI(title="TripWise", description="One to five days in Midtown. Local minutes and US cents.")
catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
ids = {p["id"] for p in catalog["places"]}
categories = {p["category"] for p in catalog["places"]}

Minute = Annotated[int, Field(strict=True, ge=0, le=1440)]
Money = Annotated[int, Field(strict=True, ge=0)]
Mode = Literal["walk", "subway", "taxi"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Booking(Input):
    place_id: str
    start_minute: Minute


class Preferences(Input):
    on: date
    start_minute: Minute
    end_minute: Minute
    budget_cents: Money
    ratings: dict[str, Annotated[int, Field(strict=True, ge=0, le=5)]]
    style: Literal["balanced", "budget", "efficient", "relaxed", "explorer"] = "balanced"
    allowed_modes: set[Mode] = Field(default={"walk", "subway", "taxi"}, min_length=1)
    excluded: set[str] = Field(default_factory=set)

    @model_validator(mode="after")
    def check_inputs(self):
        if self.start_minute >= self.end_minute:
            raise ValueError("Finish time must be after start time.")
        if self.ratings.keys() - categories:
            raise ValueError("Unknown interest category.")
        if self.excluded - ids:
            raise ValueError("Unknown attraction ID.")
        return self


class DayChoices(Input):
    must_visit: str | None = None
    reservation: Booking | None = None

    def commitments(self) -> Commitments:
        booking = self.reservation
        return Commitments(self.must_visit, (booking.place_id, booking.start_minute) if booking else None)


class TripRequest(Preferences):
    days: list[DayChoices] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_days(self):
        if self.on > date.max - timedelta(days=len(self.days) - 1):
            raise ValueError("Choose an earlier start date.")
        required = set().union(*(d.commitments().required for d in self.days))
        if required - ids:
            raise ValueError("Unknown attraction ID.")
        if required & self.excluded:
            raise ValueError("A required place cannot also be excluded.")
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
        return TripRequest(**self.model_dump(exclude={"must_visit", "reservation"}),
                           days=[DayChoices(must_visit=self.must_visit, reservation=self.reservation)])


class Delay(Input):
    completed: Annotated[int, Field(strict=True, ge=0)]
    delay_minutes: Minute
    spent_cents: Money | None = None


class Stop(BaseModel):
    place_id: str
    name: str
    mode: Mode
    travel_minutes: int
    fare_cents: int
    admission_cents: int
    arrival_minute: int
    start_minute: int
    end_minute: int


class DayResponse(BaseModel):
    on: date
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
_snapshots: OrderedDict[str, Trip] = OrderedDict()
_lock = Lock()


def describe(day: PlannedDay) -> DayResponse:
    schedule = day.schedule
    stops = []
    for leg in schedule.legs:
        visit = leg.visit
        stops.append(Stop(
            place_id=visit.place.key, name=visit.place.name, mode=leg.travel.mode,
            travel_minutes=leg.travel.minutes, fare_cents=leg.travel.fare_cents,
            admission_cents=visit.place.admission_cents, arrival_minute=leg.arrival_minute,
            start_minute=visit.start_minute, end_minute=visit.end_minute,
        ))
    return DayResponse(
        on=day.on, stops=stops, completed=day.completed, spent_cents=day.spent_cents,
        reserved_cents=day.reserved_cents, resume_minute=day.resume_minute,
        total_cents=schedule.total_cents, travel_minutes=schedule.travel_minutes,
        walking_minutes=schedule.walking_minutes, wait_minutes=schedule.wait_minutes,
    )


def remember(trip: Trip) -> TripResponse:
    key = uuid4().hex
    with _lock:
        _snapshots[key] = trip
        if len(_snapshots) > 128:
            _snapshots.popitem(last=False)
    return TripResponse(
        id=key, days=[describe(d) for d in trip.days], total_cents=trip.total_cents,
        spent_cents=trip.spent_cents, pending_cents=trip.total_cents - trip.spent_cents,
        remaining_cents=trip.budget_cents - trip.total_cents,
    )


def conflict(error: Conflict):
    raise HTTPException(409, detail={"place": error.place_name, "reasons": error.reasons})


@app.get("/api/places")
def places_for_day(on: date):
    """Include closed locations so the traveler can see why a stop is unavailable."""
    return {
        "origin": catalog["origin"],
        "places": [{**row, "hours": row["hours"][on.weekday()]} for row in catalog["places"]],
        "checked_on": catalog["checked_on"],
    }


@app.post("/api/trips", status_code=201)
def create_trip(request: TripRequest) -> TripResponse:
    result = plan_trip(
        request.on, [d.commitments() for d in request.days],
        start_minute=request.start_minute, end_minute=request.end_minute,
        budget_cents=request.budget_cents, ratings=request.ratings, style=request.style,
        allowed_modes=frozenset(request.allowed_modes), excluded=frozenset(request.excluded),
        load=load_midtown,
    )
    if isinstance(result, Conflict):
        conflict(result)
    if len(result.days) == 1 and not result.days[0].schedule.legs:
        conflict(Conflict("No visits fit", ("Try more time, a higher budget or different interests.",)))
    return remember(result)


def lookup(trip_id: str) -> Trip:
    with _lock:
        prior = _snapshots.get(trip_id)
    if prior is None:
        raise HTTPException(404, "Plan expired. Generate a new itinerary.")
    return prior


def preview(prior: Trip, day_number: int, delay: Delay) -> TripPreview:
    try:
        result = preview_trip_delay(prior, day_number - 1, **delay.model_dump(), load=load_midtown)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if isinstance(result, Conflict):
        conflict(result)
    updated, change = result
    return TripPreview(
        preview=remember(updated), method=change.method, resume_minute=change.resume_minute,
        spent_cents=change.spent_cents,
        reasons=list(change.original_conflict.reasons) if change.original_conflict else [],
    )


@app.post("/api/trips/{trip_id}/days/{day_number}/replan")
def preview_day(trip_id: str, day_number: int, delay: Delay) -> TripPreview:
    """Day numbers start at 1. Spending is cumulative for that day only."""
    return preview(lookup(trip_id), day_number, delay)


@app.post("/api/plans", status_code=201)
def create_plan(request: PlanRequest) -> Itinerary:
    trip = create_trip(request.as_trip())
    return Itinerary(id=trip.id, **trip.days[0].model_dump())


@app.post("/api/plans/{plan_id}/replan")
def preview_delay(plan_id: str, delay: Delay) -> ReplanResponse:
    prior = lookup(plan_id)
    if len(prior.days) != 1:
        raise HTTPException(422, "Choose a day using the trip endpoint.")
    reply = preview(prior, 1, delay)
    day = Itinerary(id=reply.preview.id, **reply.preview.days[0].model_dump())
    return ReplanResponse(preview=day, **reply.model_dump(exclude={"preview"}))
