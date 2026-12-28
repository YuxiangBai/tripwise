"""Local API for one traveler. Run from backend with python3 -m uvicorn tripwise.api:app."""

import json
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tripwise.catalog import CATALOG, load_midtown
from tripwise.feasibility import Conflict, Schedule
from tripwise.local_search import optimize_day
from tripwise.models import DayRequest, Visit
from tripwise.replan import replan_after_delay

app = FastAPI(title="TripWise", description="One day in Midtown. Local minutes and US cents.")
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


class PlanRequest(Input):
    on: date
    start_minute: Minute
    end_minute: Minute
    budget_cents: Money
    ratings: dict[str, Annotated[int, Field(strict=True, ge=0, le=5)]]
    style: Literal["balanced", "budget", "efficient", "relaxed", "explorer"] = "balanced"
    allowed_modes: set[Mode] = Field(default={"walk", "subway", "taxi"}, min_length=1)
    must_visit: str | None = None
    excluded: set[str] = Field(default_factory=set)
    reservation: Booking | None = None

    @model_validator(mode="after")
    def check_inputs(self):
        if self.start_minute >= self.end_minute:
            raise ValueError("Finish time must be after start time.")
        if self.ratings.keys() - categories:
            raise ValueError("Unknown interest category.")
        required = {self.must_visit} if self.must_visit is not None else set()
        if self.reservation:
            required.add(self.reservation.place_id)
        if (required | self.excluded) - ids:
            raise ValueError("Unknown attraction ID.")
        if required & self.excluded:
            raise ValueError("A required place cannot also be excluded.")
        if not required and not any(self.ratings.values()):
            raise ValueError("Choose at least one interest or required place.")
        return self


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


class Itinerary(BaseModel):
    id: str
    stops: list[Stop]
    completed: int
    total_cents: int
    travel_minutes: int
    walking_minutes: int
    wait_minutes: int


class ReplanResponse(BaseModel):
    preview: Itinerary
    method: str
    reasons: list[str]
    resume_minute: int
    spent_cents: int


@dataclass(frozen=True)
class Snapshot:
    request: PlanRequest
    day: DayRequest
    schedule: Schedule
    completed: int = 0
    delay_minutes: int = 0


# Temporary immutable snapshots for a single-process demo. No client-supplied fares or schedules.
_snapshots: OrderedDict[str, Snapshot] = OrderedDict()
_lock = Lock()


def remember(snapshot: Snapshot) -> Itinerary:
    key = uuid4().hex
    with _lock:
        _snapshots[key] = snapshot
        if len(_snapshots) > 128:
            _snapshots.popitem(last=False)

    schedule = snapshot.schedule
    stops = []
    for leg in schedule.legs:
        visit = leg.visit
        stops.append(Stop(
            place_id=visit.place.key, name=visit.place.name, mode=leg.travel.mode,
            travel_minutes=leg.travel.minutes, fare_cents=leg.travel.fare_cents,
            admission_cents=visit.place.admission_cents, arrival_minute=leg.arrival_minute,
            start_minute=visit.start_minute, end_minute=visit.end_minute,
        ))
    return Itinerary(id=key, stops=stops, completed=snapshot.completed,
                     total_cents=schedule.total_cents, travel_minutes=schedule.travel_minutes,
                     walking_minutes=schedule.walking_minutes, wait_minutes=schedule.wait_minutes)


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


@app.post("/api/plans", status_code=201)
def create_plan(request: PlanRequest) -> Itinerary:
    origin, places, travel = load_midtown(request.on)
    booking = request.reservation
    for key in [request.must_visit, booking.place_id if booking else None]:
        if key and key not in places:
            conflict(Conflict(key, ("This place is closed on the selected day.",)))
    day = DayRequest(
        request.start_minute, request.end_minute, request.budget_cents,
        frozenset(request.allowed_modes), request.must_visit, frozenset(request.excluded),
        Visit(places[booking.place_id], booking.start_minute) if booking else None,
    )
    result = optimize_day(day, origin, places, travel, request.ratings, style=request.style)
    if isinstance(result, Conflict):
        conflict(result)
    if not result.schedule.legs:
        conflict(Conflict("No visits fit", ("Try more time, a higher budget or different interests.",)))
    return remember(Snapshot(request, day, result.schedule))


@app.post("/api/plans/{plan_id}/replan")
def preview_delay(plan_id: str, delay: Delay) -> ReplanResponse:
    """Return a separate preview. Use its ID for subsequent changes only if accepted."""
    with _lock:
        prior = _snapshots.get(plan_id)
    if prior is None:
        raise HTTPException(404, "Plan expired. Generate a new itinerary.")
    if not prior.completed <= delay.completed <= len(prior.schedule.legs):
        raise HTTPException(422, "Completed visits must be in order and within the itinerary.")

    request = prior.request
    origin, places, travel = load_midtown(request.on)
    # New delays at the same stop accumulate relative to its scheduled finish.
    minutes = delay.delay_minutes
    if delay.completed == prior.completed:
        minutes += prior.delay_minutes
    result = replan_after_delay(
        prior.day, origin, places, travel, request.ratings, prior.schedule,
        completed=delay.completed, delay_minutes=minutes, spent_cents=delay.spent_cents,
        style=request.style,
    )
    if isinstance(result, Conflict):
        conflict(result)
    updated = Snapshot(request, prior.day, result.updated, delay.completed, minutes)
    return ReplanResponse(
        preview=remember(updated), method=result.method, resume_minute=result.resume_minute,
        spent_cents=result.spent_cents,
        reasons=list(result.original_conflict.reasons) if result.original_conflict else [],
    )
