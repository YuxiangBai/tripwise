"""Earliest scheduled subway arrival for a particular NYC date and departure."""

import gzip
import json
from bisect import bisect_left
from datetime import timedelta
from functools import lru_cache
from math import ceil
from pathlib import Path

from tripwise.models import TravelOption
from tripwise.subway import NETWORK, TRANSFERS, line_name, nearby, service_ids


def covered(on):
    stamp = on.strftime("%Y%m%d")
    return NETWORK["feed"]["feed_start_date"] <= stamp <= NETWORK["feed"]["feed_end_date"]


@lru_cache(maxsize=1)
def timetables():
    with gzip.open(Path(__file__).with_name("subway_timetable.json.gz"), "rt", encoding="utf-8") as file:
        data = json.load(file)
    if data["version"] != NETWORK["feed"]["feed_version"]:
        raise ValueError("The subway network and timetable must come from the same GTFS feed.")
    return data["services"]


@lru_cache(maxsize=16)
def runs(services, previous):
    patterns = []
    for service in services:
        for line, stations, arrivals, departures, starts in timetables().get(service, ()):
            if previous:
                # GTFS times past 24:00 still belong to the preceding service day.
                starts = [t - 86400 for t in starts if t + arrivals[-1] >= 86400]
            if starts:
                patterns.append((line, stations, arrivals, departures, starts))
    return patterns


def earliest(patterns, access, egress, when, transfers):
    """One scan per boarding, on patterns whose runs share exact stop-time offsets."""
    ready = {station: (when + walk, walk, ()) for station, walk in access}
    destination = None
    for _ in range(3):
        arrivals = {}
        for line, stations, arrival_offsets, departure_offsets, starts in patterns:
            onboard = None
            for station, arrival, departure in zip(stations, arrival_offsets, departure_offsets):
                if onboard:
                    start, walk, history, entry, boarded = onboard
                    at = start + arrival
                    known = arrivals.get(station)
                    if (destination is None or at <= destination[0]) and (known is None or (at, walk) < known[:2]):
                        segment = line, entry, boarded, station, at
                        arrivals[station] = at, walk, history + (segment,)
                if station in ready:
                    at, walk, history = ready[station]
                    i = bisect_left(starts, at - departure)
                    if i < len(starts) and (onboard is None or (starts[i], walk) < onboard[:2]):
                        onboard = starts[i], walk, history, station, starts[i] + departure
        for station, exit_walk in egress:
            if station in arrivals:
                at, walk, legs = arrivals[station]
                candidate = at + exit_walk, walk + exit_walk, legs
                if destination is None or candidate[:2] < destination[:2]:
                    destination = candidate
        ready = {}
        for station, (at, walk, legs) in arrivals.items():
            for target, duration in transfers.get(station, ()):
                label = at + duration, walk + duration, legs
                if (destination is None or label[0] < destination[0]) and (
                        target not in ready or label[:2] < ready[target][:2]):
                    ready[target] = label
        if not ready:
            break
    return destination


def clock(seconds):
    hour, rest = divmod(seconds, 3600)
    minute, second = divmod(rest, 60)
    return f"{hour:02d}:{minute:02d}" + (f":{second:02d}" if second else "")


@lru_cache(maxsize=512)
def scheduled_option(a, za, b, zb, on, minute, fare):
    access, egress = nearby(a, za), nearby(b, zb)
    if not access or not egress:
        return None
    patterns = runs(service_ids(on), False)
    previous = on - timedelta(days=1)
    if covered(previous):
        patterns = patterns + runs(service_ids(previous), True)
    when = minute * 60
    result = earliest(patterns, access, egress, when, TRANSFERS)
    if result is None:
        return None
    at, walking, legs = result
    stations = NETWORK["stations"]
    directions = []
    for line, start, boarded, end, arrived in legs:
        directions.append(f"{line_name(line)} · {stations[start][0]} {clock(boarded)} → "
                          f"{stations[end][0]} {clock(arrived)}")
    first_walk = dict(access)[legs[0][1]]
    exit_walk = dict(egress)[legs[-1][3]]
    via = (f"Walk {ceil(first_walk / 60)} min · " + " · transfer to ".join(directions)
           + f" · walk {ceil(exit_walk / 60)} min to stop")
    return TravelOption("subway", ceil((at - when) / 60), fare, ceil(walking / 60), via, "mta")
