"""Build the bundled offline subway data from an MTA GTFS zip and station CSV."""

import argparse
import csv
import gzip
import json
from collections import defaultdict
from io import TextIOWrapper
from itertools import groupby
from pathlib import Path
from statistics import median
from zipfile import ZipFile

BOROUGHS = {"M": "Manhattan", "Bk": "Brooklyn", "Q": "Queens", "Bx": "Bronx", "SI": "Staten Island"}


def seconds(clock):
    h, m, s = map(int, clock.split(":"))
    return 3600 * h + 60 * m + s


def build(feed, directory):
    def rows(name):
        with feed.open(name + ".txt") as raw:
            yield from csv.DictReader(TextIOWrapper(raw, encoding="utf-8-sig"))

    boroughs = {r["gtfs_stop_id"]: BOROUGHS[r["borough"]] for r in csv.DictReader(directory)}
    stops, parents = {}, {}
    for r in rows("stops"):
        key = r["stop_id"]
        parents[key] = r["parent_station"] or key
        if r["location_type"] == "1":
            zone = boroughs[key]
            if key == "H04":
                zone = "Broad Channel"
            elif key.startswith("H") and key[1:].isdigit() and int(key[1:]) >= 6:
                zone = "Rockaway"
            stops[key] = [r["stop_name"], float(r["stop_lat"]), float(r["stop_lon"]), zone]

    trips = {r["trip_id"]: (r["service_id"], r["route_id"]) for r in rows("trips")}
    patterns = defaultdict(list)
    timetable = defaultdict(list)
    seen = set()
    for trip, group in groupby(rows("stop_times"), key=lambda r: r["trip_id"]):
        if trip in seen:
            raise ValueError("Expected stop_times grouped by trip ID")
        seen.add(trip)
        calls = sorted(group, key=lambda r: int(r["stop_sequence"]))
        start = seconds(calls[0]["departure_time"])
        if len(calls) < 2:
            continue
        stations = tuple(parents[r["stop_id"]] for r in calls)
        offsets = [seconds(r["arrival_time"]) - start for r in calls]
        departures = tuple(seconds(r["departure_time"]) - start for r in calls)
        timetable[(*trips[trip], stations, tuple(offsets), departures)].append(start)
        if not 6 * 3600 <= start < 22 * 3600:
            continue
        offsets[0] = 0
        patterns[(*trips[trip], stations)].append((start, offsets))

    services = defaultdict(list)
    for (service, route, stations), runs in sorted(patterns.items()):
        starts = sorted(start for start, _ in runs)
        gaps = [b - a for a, b in zip(starts, starts[1:]) if b > a]
        # A representative half-headway for this stopping pattern, in seconds.
        wait = round(median(gaps) / 2) if gaps else 1800
        offsets = [round(median(times)) for times in zip(*(offset for _, offset in runs))]
        services[service].append([route, stations, offsets, max(30, wait)])
    transfers = [[parents[r["from_stop_id"]], parents[r["to_stop_id"]], int(r["min_transfer_time"])]
                 for r in rows("transfers") if r["transfer_type"] == "2"]
    schedules = defaultdict(list)
    for (service, route, stations, arrivals, departures), starts in sorted(timetable.items()):
        schedules[service].append([route, stations, arrivals, departures, sorted(set(starts))])
    return schedules, dict(feed=next(rows("feed_info")), calendar=list(rows("calendar")),
                exceptions=list(rows("calendar_dates")), stations=stops, transfers=transfers, services=services)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gtfs", type=Path)
    parser.add_argument("station_csv", type=Path)
    args = parser.parse_args()
    with ZipFile(args.gtfs) as archive, args.station_csv.open(encoding="utf-8-sig") as directory:
        schedules, data = build(archive, directory)
    target = Path(__file__).resolve().parents[1] / "tripwise" / "subway_network.json"
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    timetable = {"version": data["feed"]["feed_version"], "services": schedules}
    encoded = json.dumps(timetable, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    target.with_name("subway_timetable.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
