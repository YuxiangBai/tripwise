"""Offline citywide travel estimates over selected bridges and subway corridors."""
from functools import lru_cache
from heapq import heappop, heappush
from math import ceil, cos, hypot, radians

from tripwise.models import TravelOption


def km(a, b):
    return hypot((a[0] - b[0]) * 111, (a[1] - b[1]) * 111 * cos(radians(40.75)))


# Bridge approaches and approximate crossing lengths in km.
BRIDGES = [
    ("Manhattan", (40.7124,-74.0048), "Brooklyn", (40.6996,-73.9895), 1.9, "Brooklyn Bridge"),
    ("Manhattan", (40.7187,-73.9884), "Brooklyn", (40.7106,-73.9633), 2.3, "Williamsburg Bridge"),
    ("Manhattan", (40.7587,-73.9645), "Queens", (40.7506,-73.9405), 2.4, "Queensboro Bridge"),
    ("Brooklyn", (40.6994,-73.9115), "Queens", (40.6997,-73.9113), 0.05, "Myrtle Avenue at the borough boundary"),
    ("Brooklyn", (40.7371,-73.9529), "Queens", (40.7433,-73.9511), 0.9, "Pulaski Bridge"),
    ("Manhattan", (40.8073,-73.9335), "Bronx", (40.8092,-73.9301), 0.5, "Third Avenue Bridge"),
    ("Manhattan", (40.8026,-73.9294), "Bronx", (40.8035,-73.9255), 0.5, "Willis Avenue Bridge"),
    ("Bronx", (40.8569,-73.7957), "City Island", (40.8555,-73.7908), 0.5, "City Island Bridge"),
    ("Queens", (40.6504,-73.8374), "Broad Channel", (40.6385,-73.8328), 1.5, "Joseph P. Addabbo Memorial Bridge"),
    ("Broad Channel", (40.5967,-73.8207), "Rockaway", (40.5858,-73.8193), 1.3, "Cross Bay Bridge"),
]


@lru_cache(maxsize=32768)
def land(a, za, b, zb, driving=False):
    if za == zb:
        return km(a,b)*1.3, ""
    queue = [(0., za, a, (), (za,))]
    while queue:
        dist, zone, point, names, visited = heappop(queue)
        if zone == zb:
            return dist, " → ".join(names)
        for start, entry, end, exit, length, name in BRIDGES:
            if end == zone:
                if driving and name == "Willis Avenue Bridge":
                    continue
                start, end, entry, exit = end, start, exit, entry
            elif driving and name == "Third Avenue Bridge":
                continue
            if start != zone or end in visited:
                continue
            cost = dist + km(point,entry)*1.3 + length
            if end == zb:
                cost += km(exit,b)*1.3
            heappush(queue,(cost,end,exit,names+(name,),visited+(end,)))
    return float("inf"), ""


# Ordered stations and approximate cumulative ride minutes. Only direct rides
# with nearby stations on the same land areas are offered.
LINES = {
    "7": [
        ("34 St–Hudson Yards","Manhattan",40.754,-74.002,0),
        ("Times Sq","Manhattan",40.7555,-73.987,4),
        ("5 Av","Manhattan",40.7538,-73.9819,6),
        ("Grand Central","Manhattan",40.7528,-73.976,8),
        ("Vernon Blvd","Queens",40.7426,-73.9536,13),
        ("Court Sq","Queens",40.747,-73.945,17),
        ("111 St","Queens",40.7517,-73.8553,37),
        ("Mets–Willets Point","Queens",40.7546,-73.8456,40),
        ("Flushing–Main St","Queens",40.7596,-73.83,43)],
    "4": [
        ("161 St–Yankee Stadium","Bronx",40.8279,-73.9257,0),
        ("86 St","Manhattan",40.7795,-73.9556,14),
        ("59 St","Manhattan",40.7625,-73.9679,19),
        ("Grand Central","Manhattan",40.7528,-73.976,23),
        ("14 St–Union Sq","Manhattan",40.7347,-73.99,29),
        ("Brooklyn Bridge–City Hall","Manhattan",40.713,-74.004,36),
        ("Wall St","Manhattan",40.7076,-74.0119,40),
        ("Bowling Green","Manhattan",40.7048,-74.014,42),
        ("Borough Hall","Brooklyn",40.693,-73.99,47),
        ("Atlantic Av","Brooklyn",40.684,-73.977,53)],
}


@lru_cache(maxsize=2048)
def stations(point, zone, line):
    return [(name, ceil(km(point,(lat,lon))*1.3*12), ride)
            for name, area, lat, lon, ride in LINES[line]
            if area == zone and km(point,(lat,lon))*1.3 <= 1.5]


def options(a, za, b, zb):
    if za != zb and "Staten Island" in (za, zb):
        if za == "Staten Island":
            a, za, b, zb = b, zb, a, za
        approach, bridge = land(a,za,(40.7013,-74.0133),"Manhattan")
        walking = ceil(12*(approach + km((40.6437,-74.0736),b)*1.3))
        return [TravelOption("ferry", walking+55, 0, walking,
                             (bridge+" · " if bridge else "")+"Whitehall ↔ St. George · 25 min sailing + 30 min boarding allowance")]
    distance, crossing = land(a,za,b,zb)
    choices = [TravelOption("walk",ceil(distance*12),via=crossing)]
    road, via = land(a,za,b,zb,True)
    if road >= .5:
        choices.append(TravelOption("taxi",5+ceil(road*4),700+round(road*250),via=via))
    best = None
    for line in LINES:
        for start, access, t in stations(a,za,line):
            for end, egress, u in stations(b,zb,line):
                if t == u:
                    continue
                candidate = (access+egress+6+abs(t-u), access+egress, f"{line} train · {start} → {end}")
                if best is None or candidate < best:
                    best = candidate
    if best:
        minutes, walking, via = best
        choices.append(TravelOption("subway",minutes,300,walking,via))
    return choices
