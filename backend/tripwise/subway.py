"""Daytime subway estimates from scheduled MTA stopping patterns and transfer links."""

import json
from collections import defaultdict
from datetime import date
from functools import lru_cache
from math import ceil, cos, hypot, radians
from pathlib import Path

from tripwise.models import TravelOption

NETWORK = json.loads(Path(__file__).with_name("subway_network.json").read_text(encoding="utf-8"))
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
TRANSFERS = defaultdict(list)
for start, end, duration in NETWORK["transfers"]:
    TRANSFERS[start].append((end, duration))


@lru_cache(maxsize=366)
def service_ids(on: date):
    stamp = on.strftime("%Y%m%d")
    info = NETWORK["feed"]
    # Outside this snapshot, use its regular weekly pattern as a planning estimate.
    outside = not info["feed_start_date"] <= stamp <= info["feed_end_date"]
    active = {r["service_id"] for r in NETWORK["calendar"] if r[WEEKDAYS[on.weekday()]] == "1"
              and (outside or r["start_date"] <= stamp <= r["end_date"])}
    for r in NETWORK["exceptions"]:
        if r["date"] == stamp:
            if r["exception_type"] == "1":
                active.add(r["service_id"])
            else:
                active.discard(r["service_id"])
    return tuple(sorted(active))


@lru_cache(maxsize=1024)
def nearby(point, zone):
    found = []
    for station, (_, lat, lon, area) in NETWORK["stations"].items():
        if zone != area:
            continue
        distance = 1.3 * hypot((point[0] - lat) * 111, (point[1] - lon) * 111 * cos(radians(40.75)))
        if distance <= 1.5:
            found.append((station, ceil(distance * 720)))
    return tuple(found)


@lru_cache(maxsize=384)
def reachable(access, services):
    """Scan each directed pattern once per boarding round, for all destinations."""
    # Labels contain elapsed seconds, walking seconds and completed train segments.
    ready = {station: (walk, walk, ()) for station, walk in access}
    best = {}
    for _ in range(3):  # A direct ride or up to two transfers.
        if not ready:
            break
        arrivals = {}
        for service in services:
            for route, stops, offsets, wait in NETWORK["services"].get(service, ()):
                onboard = None
                for station, offset in zip(stops, offsets):
                    if onboard is not None:
                        base, walk, previous, entry = onboard
                        elapsed = base + offset
                        known = arrivals.get(station)
                        if known is None or (elapsed, walk) < known[:2]:
                            arrivals[station] = elapsed, walk, previous + ((route, entry, station),)
                    label = ready.get(station)
                    if label:
                        elapsed, walk, previous = label
                        candidate = elapsed + wait - offset
                        if onboard is None or (candidate, walk) < onboard[:2]:
                            onboard = candidate, walk, previous, station
        ready = {}
        for station, label in arrivals.items():
            if station in best and best[station][:2] <= label[:2]:
                continue
            best[station] = label
            elapsed, walk, segments = label
            for target, seconds in TRANSFERS[station]:
                connection = elapsed + seconds, walk + seconds, segments
                if target not in ready or connection[:2] < ready[target][:2]:
                    ready[target] = connection
    return best


@lru_cache(maxsize=32768)
def subway_option(a, za, b, zb, services):
    access, egress = nearby(a, za), nearby(b, zb)
    if not access or not egress:
        return None
    best = reachable(access, services)
    candidates = [(best[s][0] + walk, best[s][1] + walk, best[s][2])
                  for s, walk in egress if s in best]
    if not candidates:
        return None
    elapsed, walking, legs = min(candidates)
    names = NETWORK["stations"]
    via = " · transfer to ".join(f"{line_name(route)} · {names[start][0]} → {names[end][0]}"
                                for route, start, end in legs)
    via = "MTA daytime estimate · " + via
    return TravelOption("subway", ceil(elapsed / 60), 300, ceil(walking / 60), via)


def line_name(route):
    special = {"GS": "42 St Shuttle", "FS": "Franklin Av Shuttle", "H": "Rockaway Park Shuttle",
               "SI": "Staten Island Railway", "6X": "6 express train", "7X": "7 express train",
               "FX": "F express train"}
    return special.get(route, route + " train")
