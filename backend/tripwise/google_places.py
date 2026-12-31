"""Resolve a selected place ID for planning. Only the ID belongs in saved settings."""

import os
import re
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock
from time import monotonic

from tripwise import google_quota

import httpx
from fastapi import HTTPException

COUNTIES = {"New York County": "Manhattan", "Kings County": "Brooklyn",
            "Queens County": "Queens", "Bronx County": "Bronx", "Richmond County": "Staten Island"}


# Briefly reuse a verified selection across catalog loads, generation and previews.
_recent = OrderedDict()
_lock = Lock()
_pending = {}


def resolve_origin(origin_id: str) -> dict:
    place_id = origin_id.removeprefix("google:")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
        raise HTTPException(422, "Search for the address again and select a result from the list.")
    key = os.environ.get("TRIPWISE_GOOGLE_MAPS_KEY")
    if not key:
        raise HTTPException(503, "Address search is unavailable. Choose a location from the TripWise list to continue.")
    cache_key = (key, place_id)
    with _lock:
        hit = _recent.get(cache_key)
        if hit and hit[0] > monotonic():
            return hit[1].copy()
        _recent.pop(cache_key, None)
        pending = _pending.get(cache_key)
        owner = pending is None
        if owner:
            pending = _pending[cache_key] = Future()

    if not owner:
        return pending.result().copy()
    try:
        location = _lookup(place_id, key, origin_id)
        with _lock:
            _recent[cache_key] = (monotonic() + 900, location)
            if len(_recent) > 256:
                _recent.popitem(last=False)
        pending.set_result(location)
        return location.copy()
    except BaseException as exc:
        pending.set_exception(exc)
        raise
    finally:
        with _lock:
            del _pending[cache_key]


def _lookup(place_id, key, origin_id):
    if google_quota.paused("places", key):
        raise HTTPException(503, "Google address search is temporarily paused. Choose a built-in location or retry later.")
    try:
        response = httpx.get(f"https://places.googleapis.com/v1/places/{place_id}",
                             params={"languageCode": "en"},
                             headers={"X-Goog-Api-Key": key,
                                      "X-Goog-FieldMask": "displayName,formattedAddress,addressComponents,location"},
                             timeout=5)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            google_quota.pause("places", key, exc.response.headers.get("Retry-After"))
        if exc.response.status_code == 404:
            raise HTTPException(422, "This location is unavailable. Choose another location.") from exc
        raise HTTPException(503, "Google couldn’t confirm this address. Choose a location from the TripWise list or try again later.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "TripWise couldn’t reach Google. Try again or choose a location from the TripWise list.") from exc
    try:
        place = response.json()
        parts = {kind: part for part in place["addressComponents"] for kind in part["types"]}
        county = parts.get("administrative_area_level_2", {}).get("longText")
        borough = COUNTIES.get(county) or parts.get("sublocality_level_1", {}).get("longText")
        lat, lon = place["location"]["latitude"], place["location"]["longitude"]
        inside_bounds = 40.49 <= lat <= 40.92 and -74.26 <= lon <= -73.70
        name = (place.get("displayName") or {}).get("text") or place.get("formattedAddress") or "Selected location"
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(503, "Google couldn’t confirm this address. Choose a location from the TripWise list.") from exc
    if (parts.get("administrative_area_level_1", {}).get("shortText") != "NY"
            or borough not in COUNTIES.values() or not inside_bounds):
        raise HTTPException(422, "Choose a location within the five boroughs of New York City.")
    return {"id": origin_id, "borough": borough, "lat": lat, "lon": lon, "name": name}
