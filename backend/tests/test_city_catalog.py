"""Citywide catalog checks. The Midtown fixture remains a separate regression suite."""

import json
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from tripwise.api import app
from tripwise.catalog import CATALOG, MIDTOWN, LocalProvider, load_midtown
from tripwise.storage import TripStore


THURSDAY = date(2027, 1, 14)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(CATALOG.read_text())
        self.provider = LocalProvider(self.data)

    def test_inventory(self):
        places = self.data["places"]
        self.assertEqual(len({p["id"] for p in places}), 100)
        self.assertEqual(Counter(p["borough"] for p in places),
                         {"Manhattan": 56, "Brooklyn": 17, "Queens": 12, "Bronx": 9, "Staten Island": 6})
        fixture = json.loads(MIDTOWN.read_text())
        self.assertEqual({p["category"] for p in places}, {p["category"] for p in fixture["places"]})
        self.assertTrue({p["id"] for p in fixture["places"]} <= {p["id"] for p in places})
        for p in places:
            with self.subTest(place=p["id"]):
                self.assertRegex(p["id"], r"^[a-z0-9-]+$")
                self.assertTrue(p["name"] and p["aliases"] and p["neighborhood"] and p["note"])
                self.assertTrue(40.49 <= p["lat"] <= 40.92 and -74.26 <= p["lon"] <= -73.70)
                self.assertTrue(p["source"].startswith("https://"))
                date.fromisoformat(p["checked_on"])
                self.assertGreater(p["minutes"], 0)
                self.assertEqual(p["price_kind"] == "unknown", p["admission_cents"] is None)
                self.assertEqual(p["price_kind"] == "free", p["admission_cents"] == 0)
                self.assertEqual(p["hours_kind"] == "unknown", not any(p["hours"]))
                if p["borough"] == "Staten Island" or p["id"] == "liberty-ellis":
                    self.assertEqual(p["browse_only"], "ferry")

    def test_all_weekdays_match_display_and_exclude_browse_only_places(self):
        for offset in range(7):
            on = THURSDAY + timedelta(days=offset)
            rows = self.provider.for_day(on)["places"]
            _, places, travel = self.provider.load(on)
            self.assertEqual(set(places), {r["id"] for r in rows if r["hours"] and not r.get("browse_only")})
            for row in rows:
                key = row["id"]
                if row["available"]:
                    self.assertEqual(places[key].admission_cents, row["admission_cents"])
                    self.assertIn(("grand-central", key), travel)
                else:
                    self.assertNotIn(("grand-central", key), travel)
        self.assertEqual(len(load_midtown(THURSDAY)[1]), 9)
        self.assertEqual(len(self.provider.load(THURSDAY)[1]), 84)

    def test_weekday_exceptions(self):
        weekday = self.provider.load(THURSDAY)[1]
        saturday = self.provider.load(THURSDAY + timedelta(days=2))[1]
        wednesday = self.provider.load(THURSDAY - timedelta(days=1))[1]
        self.assertNotIn("met", wednesday)
        self.assertEqual(weekday["met"].closes_minute, 17 * 60)
        self.assertEqual(saturday["met"].closes_minute, 21 * 60)
        self.assertEqual(wednesday["mcny"].admission_cents, 0)
        self.assertEqual(weekday["nybg"].admission_cents, 3500)
        self.assertEqual(saturday["nybg"].admission_cents, 3900)

    def test_reject_invalid_records(self):
        row = self.data["places"][0]
        for bad in ({"admission_cents": None}, {"hours": []}, {"id": "moma"}, {"id": "grand-central"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                LocalProvider(self.data | {"places": [row | bad, *self.data["places"][1:]]})


class CityApiTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.path = Path(temp) / "trips.sqlite3"
        self.store = TripStore(self.path)
        self.enterContext(patch("tripwise.api.get_store", side_effect=lambda: self.store))
        self.client = self.enterContext(TestClient(app))
        self.settings = dict(on=THURSDAY.isoformat(), start_minute=540, end_minute=1080,
                             budget_cents=12000, ratings={"nature": 4, "museums": 5, "landmarks": 3},
                             days=[{"must_visit": "met"}])

    def test_city_and_sample_are_separate(self):
        path = "/api/places?on=2027-01-14"
        rows = self.client.get(path).json()["places"]
        self.assertEqual(len(rows), 100)
        self.assertEqual(len(self.client.get(path + "&catalog=midtown").json()["places"]), 9)
        request = self.settings | {"catalog": "midtown"}
        self.assertEqual(self.client.post("/api/trips", json=request).status_code, 422)
        request.update(days=[dict(must_visit="bryant", reservation=dict(place_id="moma", start_minute=900))],
                       ratings=dict(museums=5, nature=4, history=4, architecture=3, landmarks=3,
                                    food=3, entertainment=2, shopping=1))
        trip = self.client.post("/api/trips", json=request).json()
        self.assertEqual(len(trip["days"][0]["stops"]), 8)
        self.assertEqual(trip["total_cents"], 9800)

    def test_reject_unavailable_and_browse_only_commitments(self):
        for choice in ({"must_visit": "liberty-ellis"}, {"must_visit": "luna-park"},
                       {"reservation": {"place_id": "staten-island-zoo", "start_minute": 720}}):
            result = self.client.post("/api/trips", json=self.settings | {"days": [choice]})
            self.assertEqual(result.status_code, 409)
            self.assertIn("browse only", result.text)
        closed = self.client.post("/api/trips", json=self.settings | {"on": "2027-01-13"})
        self.assertEqual(closed.status_code, 409)

    def test_citywide_trip_replans_and_saves(self):
        days = [{"must_visit": "met"}, {"must_visit": "brooklyn-bridge"},
                {"reservation": {"place_id": "moma-ps1", "start_minute": 780}}]
        trip = self.client.post("/api/trips", json=self.settings | {"days": days}).json()
        keys = [s["place_id"] for day in trip["days"] for s in day["stops"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue({"met", "brooklyn-bridge", "moma-ps1"} <= set(keys))
        self.assertLessEqual(trip["total_cents"], self.settings["budget_cents"])
        saved = self.client.post("/api/saved-trips", json={"name": "City", "plan_id": trip["id"]}).json()
        self.store = TripStore(self.path)
        reopened = self.client.get("/api/saved-trips/" + saved["id"]).json()
        self.assertEqual(reopened["plan"]["days"], trip["days"])
        self.assertEqual(len(reopened["catalogs"][0]["places"]), 100)
        path = f"/api/trips/{reopened['plan']['id']}/days/2/regenerate"
        result = self.client.post(path, json={"skip": []})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn("brooklyn-bridge", [s["place_id"] for s in result.json()["preview"]["days"][1]["stops"]])

    def test_five_day_walking_trip_respects_daily_hours_and_shared_budget(self):
        days = [{"must_visit": "bryant"}, {}, {"reservation": {"place_id": "moma", "start_minute": 750}}, {}, {}]
        settings = self.settings | {"days": days, "allowed_modes": ["walk"], "end_minute": 900}
        result = self.client.post("/api/trips", json=settings)
        self.assertEqual(result.status_code, 201, result.text)
        trip = result.json()
        seen = set()
        total = 0
        self.assertEqual(len(trip["days"]), 5)
        provider = self.store.provider(self.store.catalog_id)
        for offset, day in enumerate(trip["days"]):
            on = THURSDAY + timedelta(days=offset)
            self.assertEqual(day["on"], on.isoformat())
            rows = {p["id"]: p for p in provider.for_day(on)["places"]}
            for stop in day["stops"]:
                key = stop["place_id"]
                self.assertNotIn(key, seen)
                seen.add(key)
                place = rows[key]
                self.assertTrue(place["available"])
                self.assertEqual(stop["mode"], "walk")
                opens, closes = place["hours"].split("-")
                start, end = (int(t[:2]) * 60 + int(t[3:]) for t in (opens, closes))
                self.assertGreaterEqual(stop["start_minute"], max(start, settings["start_minute"]))
                self.assertLessEqual(stop["end_minute"], min(end, settings["end_minute"]))
                self.assertEqual(stop["admission_cents"], place["admission_cents"])
                total += stop["admission_cents"] + stop["fare_cents"]
        self.assertIn("bryant", [s["place_id"] for s in trip["days"][0]["stops"]])
        booking = next(s for s in trip["days"][2]["stops"] if s["place_id"] == "moma")
        self.assertEqual(booking["start_minute"], 750)
        self.assertEqual(total, trip["total_cents"])
        self.assertLessEqual(total, settings["budget_cents"])

    def test_pre_expansion_trip_uses_its_original_catalog_after_upgrade(self):
        self.store = TripStore(self.path, MIDTOWN)
        old = self.client.post("/api/trips", json=self.settings | {"days": [{"must_visit": "moma"}]}).json()
        saved = self.client.post("/api/saved-trips", json={"name": "Old", "plan_id": old["id"]}).json()
        self.store = TripStore(self.path)
        restored = self.client.get("/api/saved-trips/" + saved["id"]).json()
        self.assertEqual(len(restored["catalogs"][0]["places"]), 9)
        self.assertEqual(old["days"], restored["plan"]["days"])
        response = self.client.post(f"/api/trips/{restored['plan']['id']}/days/1/replan",
                                    json={"completed": 0, "delay_minutes": 60})
        allowed = {p["id"] for p in restored["catalogs"][0]["places"]}
        self.assertTrue(all(s["place_id"] in allowed for s in response.json()["preview"]["days"][0]["stops"]))

    def test_river_routes_and_ferry_consent(self):
        provider = self.store.provider(self.store.catalog_id, ferry=True)
        _, places, travel = provider.load(THURSDAY)
        walk = next(x for x in travel["wall-street", "dumbo"] if x.mode == "walk")
        self.assertIn("Brooklyn Bridge", walk.via)
        self.assertGreater(walk.minutes, 25)
        subway = next(x for x in travel["grand-central", "moma-ps1"] if x.mode == "subway")
        self.assertIn("7 train", subway.via)
        self.assertFalse(any(x.mode == "subway" for x in travel["grand-central", "city-island"]))
        crossing, = travel["grand-central", "lighthouse-museum"]
        self.assertEqual((crossing.mode, crossing.minutes - crossing.walking_minutes, crossing.fare_cents),
                         ("ferry", 55, 0))
        self.assertFalse(any(x.mode == "ferry" for x in travel["lighthouse-museum", "snug-harbor"]))
        self.assertEqual(places["liberty-ellis"].duration_minutes, 300)
        settings = self.settings | {"allowed_modes": ["walk", "ferry"], "ratings": {},
                                    "days": [{"must_visit": "liberty-ellis"}]}
        result = self.client.post("/api/trips", json=settings)
        self.assertEqual(result.status_code, 201, result.text)
        stop, = result.json()["days"][0]["stops"]
        self.assertEqual(stop["end_minute"] - stop["start_minute"], 300)
        self.assertEqual(result.json()["total_cents"], 2600)
        for override in ({"allowed_modes": ["walk"]}, {"budget_cents": 2599}, {"start_minute": 720}):
            self.assertEqual(self.client.post("/api/trips", json=settings | override).status_code, 409)
        settings["days"] = [{"must_visit": "lighthouse-museum",
                             "reservation": {"place_id": "staten-island-ferry", "start_minute": 800}}]
        self.assertEqual(self.client.post("/api/trips", json=settings).status_code, 409)
