"""Resolve a selected place ID for planning. Only the ID belongs in saved settings."""

import os
import re
from collections import OrderedDict
from threading import Lock
from time import monotonic

import httpx
from fastapi import HTTPException

COUNTIES = {"New York County": "Manhattan", "Kings County": "Brooklyn",
            "Queens County": "Queens", "Bronx County": "Bronx", "Richmond County": "Staten Island"}


# Briefly reuse a verified selection across catalog loads, generation and previews.
_recent = OrderedDict()
_lock = Lock()


def resolve_origin(origin_id: str) -> dict:
    place_id = origin_id.removeprefix("google:")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
        raise HTTPException(422, "Choose a valid Google place.")
    key = os.environ.get("TRIPWISE_GOOGLE_MAPS_KEY")
    if not key:
        raise HTTPException(503, "Google address lookup needs a demo key on the server.")
    cache_key = (key, place_id)
    with _lock:
        hit = _recent.get(cache_key)
        if hit and hit[0] > monotonic():
            return hit[1].copy()
        _recent.pop(cache_key, None)
    try:
        response = httpx.get(f"https://places.googleapis.com/v1/places/{place_id}",
                             params={"languageCode": "en"},
                             headers={"X-Goog-Api-Key": key,
                                      "X-Goog-FieldMask": "displayName,formattedAddress,addressComponents,location"},
                             timeout=5)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(422, "This location is unavailable. Choose another location.") from exc
        raise HTTPException(503, "Google location lookup is unavailable. Check the key or quota and retry.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "Could not reach Google. Retry the location lookup.") from exc
    place = response.json()
    parts = {kind: part for part in place.get("addressComponents", []) for kind in part["types"]}
    county = parts.get("administrative_area_level_2", {}).get("longText")
    borough = COUNTIES.get(county) or parts.get("sublocality_level_1", {}).get("longText")
    loc = place.get("location", {})
    lat, lon = loc.get("latitude"), loc.get("longitude")
    if (parts.get("administrative_area_level_1", {}).get("shortText") != "NY"
            or borough not in COUNTIES.values() or lat is None or lon is None
            or not (40.49 <= lat <= 40.92 and -74.26 <= lon <= -73.70)):
        raise HTTPException(422, "Choose a location within the five boroughs of New York City.")
    location = {"id": origin_id, "borough": borough, "lat": lat, "lon": lon,
            "name": place.get("displayName", {}).get("text") or place.get("formattedAddress") or "Selected location"}
    with _lock:
        _recent[cache_key] = (monotonic() + 900, location)
        if len(_recent) > 256:
            _recent.popitem(last=False)
    return location.copy()
