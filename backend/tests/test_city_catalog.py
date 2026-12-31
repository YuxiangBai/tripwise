"""Citywide catalog checks. The Midtown fixture remains a separate regression suite."""

import json
import os

import httpx
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import HTTPException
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
        self.settings = dict(origin_id="grand-central", on=THURSDAY.isoformat(), start_minute=540, end_minute=1080,
                             budget_cents=12000, ratings={"nature": 4, "museums": 5, "landmarks": 3},
                             days=[{"must_visit": "met"}])

    def test_preview_ticket_from_itinerary_preserves_progress_other_days_and_saved_original(self):
        settings = self.settings | {"days": [{"must_visit": ["bryant", "frick"]}, {"must_visit": "met"}]}
        trip = self.client.post("/api/trips", json=settings).json()
        path = lambda plan: f"/api/trips/{plan['id']}/days/1"
        saved = self.client.post("/api/saved-trips", json={"name": "Original", "plan_id": trip["id"]}).json()
        self.assertNotEqual(trip["days"][0]["stops"][0]["place_id"], "frick")
        progress = self.client.post(path(trip) + "/replan", json={"completed": 1, "delay_minutes": 5}).json()["preview"]
        booking = {"place_id": "frick", "start_minute": 840, "end_minute": 930}
        result = self.client.post(path(progress) + "/booking", json=booking)
        self.assertEqual(result.status_code, 200, result.text)
        proposed = result.json()["preview"]
        day = proposed["days"][0]
        previous = progress["days"][0]
        self.assertEqual(day["stops"][0], previous["stops"][0])
        self.assertEqual((day["completed"], day["spent_cents"]), (1, previous["spent_cents"]))
        self.assertEqual(proposed["days"][1], progress["days"][1])
        self.assertLessEqual(proposed["total_cents"], settings["budget_cents"])
        stop = next(s for s in day["stops"] if s["place_id"] == "frick")
        self.assertEqual((stop["start_minute"], stop["end_minute"]), (840, 930))
        saved_path = "/api/saved-trips/" + saved["id"]
        self.assertIsNone(self.client.get(saved_path).json()["settings"]["days"][0]["reservation"])
        self.assertEqual(self.client.post(path(proposed) + "/booking", json=booking).status_code, 409)
        self.assertEqual(self.client.post(path(progress) + "/booking", json=booking | {"end_minute": 839}).status_code, 409)
        self.assertEqual(self.client.post(path(progress) + "/booking",
                                          json=booking | {"place_id": day["stops"][0]["place_id"]}).status_code, 422)
        self.client.put(saved_path, json={"name": "Ticket added", "plan_id": proposed["id"], "revision": saved["revision"]})
        reopened = self.client.get(saved_path).json()
        self.assertEqual(reopened["settings"]["days"][0]["reservation"], booking)
        self.assertEqual(reopened["plan"]["days"], proposed["days"])

    def test_multiple_tickets_persist_and_survive_edits_and_delays(self):
        first = dict(place_id="moma", start_minute=660, end_minute=720)
        second = dict(place_id="frick", start_minute=840, end_minute=915)
        settings = self.settings | {"days": [{"reservations": [second, first]}, {"must_visit": "met"}]}
        result = self.client.post("/api/trips", json=settings)
        self.assertEqual(result.status_code, 201, result.text)
        plan = result.json()

        def check(plan, expected):
            day = plan["days"][0]
            self.assertEqual([b["place_id"] for b in day["reservations"]], [b["place_id"] for b in expected])
            for booking in expected:
                stop = next(s for s in day["stops"] if s["place_id"] == booking["place_id"])
                self.assertEqual((stop["start_minute"], stop["end_minute"]),
                                 (booking["start_minute"], booking["end_minute"]))

        check(plan, [first, second])
        path = f"/api/trips/{plan['id']}/days/1"
        updated = second | {"start_minute": 855}
        edit = self.client.post(path + "/booking", json=updated)
        self.assertEqual(edit.status_code, 200, edit.text)
        proposed = edit.json()["preview"]
        check(proposed, [first, updated])
        self.assertEqual(proposed["days"][1], plan["days"][1])
        saved = self.client.post("/api/saved-trips", json={"name": "Two tickets", "plan_id": proposed["id"]}).json()
        reopened = self.client.get("/api/saved-trips/" + saved["id"]).json()
        self.assertEqual(reopened["settings"]["days"][0]["reservations"], [first, updated])
        day = reopened["plan"]["days"][0]
        count = next(i+1 for i,s in enumerate(day["stops"]) if s["place_id"] == "moma")
        path = f"/api/trips/{reopened['plan']['id']}/days/1"
        delay = self.client.post(path + "/replan", json={"completed": count, "delay_minutes": 5})
        self.assertEqual(delay.status_code, 200, delay.text)
        check(delay.json()["preview"], [first, updated])
        for start, message in [(715, "Overlaps"), (721, "You have 1 min")]:
            res = self.client.post(path + "/booking", json=second | {"start_minute": start})
            self.assertEqual(res.status_code, 409, res.text)
            self.assertIn(message, res.text)

    def test_two_outside_reservations_keep_separate_locations_costs_and_durations(self):
        bookings = [dict(place_id="booking:google:cafe", start_minute=690, end_minute=720, cost_cents=700),
                    dict(place_id="booking:google:dinner", start_minute=960, end_minute=1035, cost_cents=1800)]
        def venue(id):
            lon = -73.977 if id.endswith("cafe") else -73.985
            return {"id": id, "name": id, "lat": 40.75, "lon": lon, "borough": "Manhattan"}
        with patch("tripwise.api.resolve_origin", side_effect=venue):
            response = self.client.post("/api/trips", json=self.settings | {"days": [{"reservations": bookings}]})
            self.assertEqual(response.status_code, 201, response.text)
            stops = response.json()["days"][0]["stops"]
            for b in bookings:
                stop = next(s for s in stops if s["place_id"] == b["place_id"])
                self.assertEqual((stop["start_minute"], stop["end_minute"], stop["admission_cents"]),
                                 (b["start_minute"], b["end_minute"], b["cost_cents"]))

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

    def test_staten_island_start_can_walk_to_local_visits_without_ferry(self):
        response = self.client.get("/api/places", params={"on": THURSDAY.isoformat(), "origin_id": "st-george-terminal"})
        places = {p["id"]: p for p in response.json()["places"]}
        self.assertTrue(places["lighthouse-museum"]["available"])
        self.assertFalse(places["staten-island-ferry"]["available"])
        self.assertFalse(places["bryant"]["available"])
        reply = self.client.post("/api/trips", json=self.settings | {"origin_id": "st-george-terminal",
                                 "allowed_modes": ["walk"], "days": [{"must_visit": "lighthouse-museum"}]})
        self.assertEqual(reply.status_code, 201, reply.text)

    def test_flexible_stars_pins_and_bookings_round_trip(self):
        settings = self.settings | {"flexible_must": ["bryant", "moma"], "excluded": ["morgan"],
                                    "ratings": {}, "days": [{"must_visit": ["met"]},
                                    {"reservation": {"place_id": "moma", "start_minute": 780}}]}
        response = self.client.post("/api/trips", json=settings)
        self.assertEqual(response.status_code, 201, response.text)
        plan = response.json()
        ids = [[s["place_id"] for s in day["stops"]] for day in plan["days"]]
        self.assertIn("met", ids[0])
        self.assertIn("moma", ids[1])
        for key in ["bryant", "moma"]:
            self.assertEqual(sum(day.count(key) for day in ids), 1)
        self.assertFalse(any("morgan" in day for day in ids))
        saved = self.client.post("/api/saved-trips", json={"name": "Flexible", "plan_id": plan["id"]}).json()
        restored = self.client.get("/api/saved-trips/" + saved["id"]).json()["settings"]
        self.assertEqual(restored["flexible_must"], settings["flexible_must"])
        self.assertEqual(restored["days"][0]["must_visit"], ["met"])
        self.assertEqual(restored["days"][1]["must_visit"], [])
        bad = settings | {"excluded": ["bryant"]}
        self.assertEqual(self.client.post("/api/trips", json=bad).status_code, 422)

    def test_timetable_catches_and_misses_a_dinner_connection(self):
        from tripwise.subway import NETWORK
        def location(key):
            station = "721" if key == "google:hotel" else "629"
            name, lat, lon, borough = NETWORK["stations"][station]
            return dict(id=key, name=name, lat=lat, lon=lon, borough=borough)
        booking = dict(place_id="booking:google:dinner", start_minute=1044, end_minute=1064)
        settings = self.settings | dict(on="2027-01-05", origin_id="google:hotel", ratings={},
                                        allowed_modes=["subway"], start_minute=1030, end_minute=1100,
                                        days=[{"reservation": booking}])
        with patch("tripwise.api.resolve_origin", side_effect=location):
            reply = self.client.post("/api/trips", json=settings)
            self.assertEqual(reply.status_code, 201, reply.text)
            trip = reply.json()
            stop, = trip["days"][0]["stops"]
            self.assertEqual((stop["travel_source"], stop["arrival_minute"], stop["start_minute"]),
                             ("mta", 1042, 1044))
            self.assertIn("Grand Central-42 St", stop["via"])
            self.assertIn("17:19:30", stop["via"])
            later = self.client.post("/api/trips", json=settings | {"start_minute": 1032})
            self.assertEqual(later.status_code, 409)
            self.assertIn("17:25", later.text)
            self.assertIn("1 min", later.text)
            delayed = self.client.post(f"/api/trips/{trip['id']}/days/1/replan",
                                       json={"completed": 0, "delay_minutes": 2})
            self.assertEqual(delayed.status_code, 409, delayed.text)

    def test_catalog_attraction_start_survives_save_and_reopen(self):
        catalog = self.client.get("/api/places", params={"on": THURSDAY.isoformat()}).json()
        origins = {p["id"] for p in catalog["starting_points"]}
        self.assertTrue(all("start:" + p["id"] in origins for p in catalog["places"]))
        settings = self.settings | {"origin_id": "start:bryant", "ratings": {},
                                    "days": [{"must_visit": "bryant"}]}
        with patch("tripwise.api.resolve_origin", side_effect=AssertionError("Unexpected Google lookup")):
            trip = self.client.post("/api/trips", json=settings)
            self.assertEqual(trip.status_code, 201, trip.text)
            stop = trip.json()["days"][0]["stops"][0]
            self.assertEqual((stop["place_id"], stop["travel_minutes"]), ("bryant", 0))
            saved = self.client.post("/api/saved-trips", json={"name": "Park", "plan_id": trip.json()["id"]}).json()
            restored = self.client.get("/api/saved-trips/" + saved["id"]).json()
            self.assertEqual(restored["settings"]["origin_id"], "start:bryant")
            self.assertEqual(restored["catalogs"][0]["origin"]["name"], "Bryant Park")

    def test_routes_quota_allows_generation_and_each_preview_using_local_estimates(self):
        settings = self.settings | {"days": [{"reservation": {"place_id": "bryant",
                                    "start_minute": 720, "end_minute": 750}}]}
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="demo"), patch("tripwise.google_routes.httpx.Client") as client:
            google = client.return_value.__enter__.return_value
            google.post.return_value = httpx.Response(429, request=httpx.Request("POST", "https://example.org"))
            result = self.client.post("/api/trips", json=settings)
            self.assertEqual(result.status_code, 201, result.text)
            trip = result.json()
            self.assertEqual(trip["days"][0]["stops"][0]["travel_source"], "local")
            path = f"/api/trips/{trip['id']}/days/1/"
            for action, body in [("regenerate", {}), ("replan", {"completed": 0, "delay_minutes": 10}),
                                 ("booking", {"place_id": "bryant", "start_minute": 780, "end_minute": 810})]:
                reply = self.client.post(path + action, json=body)
                self.assertEqual(reply.status_code, 200, reply.text)
                stops = reply.json()["preview"]["days"][0]["stops"]
                self.assertTrue(all(s["travel_source"] in {"local", "mta"} for s in stops))
                self.assertIn("bryant", [s["place_id"] for s in stops])
            google.post.assert_called_once()

    def test_saved_custom_locations_open_during_outage_and_recover(self):
        location = {"id": "google:test", "borough": "Manhattan", "lat": 40.752, "lon": -73.978, "name": "Hotel"}
        booking = {"place_id": "booking:google:test", "start_minute": 720, "end_minute": 780, "cost_cents": 500}
        with patch("tripwise.api.resolve_origin", return_value=location) as resolve:
            result = self.client.post("/api/trips", json=self.settings | {"origin_id": location["id"], "days": [{"reservation": booking}]})
            self.assertEqual(result.status_code, 201, result.text)
            trip = result.json()
            saved = self.client.post("/api/saved-trips", json={"name": "Lunch", "plan_id": trip["id"]}).json()
            path = "/api/saved-trips/" + saved["id"]
            resolve.side_effect = HTTPException(503, "Quota exceeded")
            reopened = self.client.get(path).json()
            self.assertEqual(reopened["plan"]["days"], trip["days"])
            self.assertEqual(reopened["settings"]["origin_id"], location["id"])
            self.assertEqual(reopened["settings"]["days"][0]["reservation"], booking)
            self.assertTrue(reopened["catalogs"][0]["locations_unavailable"])
            self.assertNotIn("lat", reopened["catalogs"][0]["origin"])
            preview = self.client.post(f"/api/trips/{reopened['plan']['id']}/days/1/regenerate", json={})
            self.assertEqual(preview.status_code, 503)
            resolve.side_effect = None
            self.assertEqual(self.client.get(path).json()["catalogs"][0]["origin"], location)
            self.assertEqual(self.client.post(f"/api/trips/{trip['id']}/days/1/regenerate", json={}).status_code, 200)

    def test_google_place_id_survives_save_and_regeneration(self):
        origin = {"id": "google:example", "borough": "Brooklyn", "lat": 40.6845,
                  "lon": -73.9774, "name": "Brooklyn hotel"}
        with patch("tripwise.api.resolve_origin", return_value=origin):
            trip = self.client.post("/api/trips", json=self.settings | {"origin_id": origin["id"]})
            self.assertEqual(trip.status_code, 201, trip.text)
            saved = self.client.post("/api/saved-trips", json={"name": "Hotel", "plan_id": trip.json()["id"]}).json()
            restored = self.client.get("/api/saved-trips/" + saved["id"]).json()
            self.assertEqual(restored["settings"]["origin_id"], origin["id"])
            self.assertEqual(restored["catalogs"][0]["origin"], origin)
            path = f"/api/trips/{restored['plan']['id']}/days/1/regenerate"
            self.assertEqual(self.client.post(path, json={}).status_code, 200)

    def test_outside_reservation_preserves_its_window_cost_and_location(self):
        venue = {"id": "google:example", "name": "Private event", "borough": "Manhattan",
                 "lat": 40.752, "lon": -73.978}
        booking = {"place_id": "booking:google:example", "start_minute": 720, "end_minute": 810, "cost_cents": 3200}
        settings = self.settings | {"days": [{}, {"reservation": booking}]}
        with patch("tripwise.api.resolve_origin", return_value=venue):
            result = self.client.post("/api/trips", json=settings)
            self.assertEqual(result.status_code, 201, result.text)
            plan = result.json()
            def check(day):
                stops = day["stops"]
                index = next(i for i, s in enumerate(stops) if s["place_id"] == booking["place_id"])
                event = stops[index]
                self.assertEqual((event["start_minute"], event["end_minute"], event["admission_cents"]),
                                 (720, 810, 3200))
                if index + 1 < len(stops):
                    after = stops[index + 1]
                    self.assertGreaterEqual(after["arrival_minute"], 810 + after["travel_minutes"])
            check(plan["days"][1])
            saved = self.client.post("/api/saved-trips", json={"name": "Event", "plan_id": plan["id"]}).json()
            restored = self.client.get("/api/saved-trips/" + saved["id"]).json()
            self.assertEqual(restored["settings"]["days"][1]["reservation"], booking)
            self.assertFalse(any(p["id"] == booking["place_id"] for p in restored["catalogs"][0]["places"]))
            self.assertEqual(restored["catalogs"][1]["places"][-1]["minutes"], 90)
            path = f"/api/trips/{restored['plan']['id']}/days/2"
            for action, body in [("regenerate", {}), ("replan", {"completed": 0, "delay_minutes": 5})]:
                reply = self.client.post(path + "/" + action, json=body)
                self.assertEqual(reply.status_code, 200, reply.text)
                check(reply.json()["preview"]["days"][1])

    def test_catalog_reservation_uses_entered_end_and_rejects_invalid_window(self):
        booking = {"place_id": "bryant", "start_minute": 720, "end_minute": 785}
        def create(end):
            return self.client.post("/api/trips", json=self.settings | {"days": [{"reservation": booking | {"end_minute": end}}]})
        reply = create(785)
        self.assertEqual(reply.status_code, 201, reply.text)
        stop = next(s for s in reply.json()["days"][0]["stops"] if s["place_id"] == "bryant")
        self.assertEqual(stop["end_minute"], 785)
        self.assertEqual(create(720).status_code, 422)
        self.assertEqual(create(1100).status_code, 409)

    def test_multiple_must_sees_and_trip_wide_skips(self):
        stars = ["market", "bryant", "times-square", "st-patrick", "nypl-shop"]
        skips = ["mad", "paley"]
        settings = self.settings | {"catalog": "midtown", "excluded": skips,
                                    "days": [{"must_visit": stars}, {"must_visit": ["moma"]}]}
        response = self.client.post("/api/trips", json=settings)
        self.assertEqual(response.status_code, 201, response.text)
        plan = response.json()
        def verify(plan):
            for day, expected in zip(plan["days"], [stars, ["moma"]]):
                keys = [s["place_id"] for s in day["stops"]]
                self.assertTrue(set(expected) <= set(keys))
                self.assertFalse(set(keys) & set(skips))
        verify(plan)
        saved = self.client.post("/api/saved-trips", json={"name": "Favorites", "plan_id": plan["id"]}).json()
        restored = self.client.get("/api/saved-trips/" + saved["id"]).json()
        self.assertEqual(restored["settings"]["days"][0]["must_visit"], stars)
        self.assertEqual(set(restored["settings"]["excluded"]), set(skips))
        path = f"/api/trips/{restored['plan']['id']}/days/1"
        res = self.client.post(path + "/replan", json={"completed": 1, "delay_minutes": 5})
        self.assertEqual(res.status_code, 200, res.text)
        verify(res.json()["preview"])
        self.assertEqual(self.client.post(path + "/regenerate", json={"skip": ["bryant"]}).status_code, 422)
        self.assertEqual(self.client.post("/api/trips", json=settings | {"end_minute": 600}).status_code, 409)

    def test_selected_origin_changes_first_leg_and_survives_reopening(self):
        settings = self.settings | {"allowed_modes": ["walk"], "ratings": {}, "days": [{"must_visit": "bryant"}]}
        for invalid in ({k: v for k, v in settings.items() if k != "origin_id"},
                        settings | {"origin_id": "unknown"}):
            self.assertEqual(self.client.post("/api/trips", json=invalid).status_code, 422)
        def plan(origin):
            reply = self.client.post("/api/trips", json=settings | {"origin_id": origin})
            self.assertEqual(reply.status_code, 201, reply.text)
            return reply.json()
        manhattan = plan("grand-central")
        brooklyn = plan("atlantic-terminal")
        self.assertGreater(brooklyn["days"][0]["travel_minutes"], manhattan["days"][0]["travel_minutes"])
        saved = self.client.post("/api/saved-trips", json={"name": "Brooklyn", "plan_id": brooklyn["id"]}).json()
        reopened = self.client.get("/api/saved-trips/" + saved["id"]).json()
        self.assertEqual(reopened["settings"]["origin_id"], "atlantic-terminal")
        self.assertEqual(reopened["catalogs"][0]["origin"]["name"], "Atlantic Terminal")
        reply = self.client.post(f"/api/trips/{reopened['plan']['id']}/days/1/replan",
                                 json={"completed": 0, "delay_minutes": 10})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["preview"]["days"][0]["travel_minutes"], brooklyn["days"][0]["travel_minutes"])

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
