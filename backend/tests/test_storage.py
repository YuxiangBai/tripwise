"""Integration tests run against a temporary file, never the traveler's database."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from tripwise.api import app
from tripwise.catalog import MIDTOWN
from tripwise.storage import TripStore


class SavedTripTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        self.store = TripStore(self.path, MIDTOWN)
        self.enterContext(patch("tripwise.api.get_store", side_effect=lambda: self.store))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.settings = dict(
            origin_id="grand-central",
            on="2027-01-14", start_minute=540, end_minute=1080, budget_cents=12000,
            ratings=dict(museums=5, nature=4, history=4, architecture=3, landmarks=3,
                         food=3, entertainment=2, shopping=1),
            allowed_modes=["subway", "taxi", "walk"], excluded=[], style="balanced",
            days=[dict(must_visit="bryant", reservation=None), dict(must_visit=None, reservation=None),
                  dict(must_visit=None, reservation=dict(place_id="moma", start_minute=900, end_minute=1005))],
        )
        self.plan = self.client.post("/api/trips", json=self.settings).json()

    def save(self, name, plan, selected_day=1):
        response = self.client.post("/api/saved-trips", json=dict(name=name, plan_id=plan["id"],
                                                                  selected_day=selected_day))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def open(self, saved):
        response = self.client.get("/api/saved-trips/" + saved["id"])
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_working_preview_survives_restart_without_creating_a_named_trip(self):
        path = f"/api/trips/{self.plan['id']}/days/1/replan"
        updated = self.client.post(path, json={"completed": 1, "delay_minutes": 5}).json()["preview"]
        self.store = TripStore(self.path, MIDTOWN)
        self.assertEqual(self.client.get("/api/saved-trips").json(), [])
        catalogs = self.client.get(f"/api/trips/{updated['id']}/catalogs").json()
        self.assertEqual(len(catalogs), len(updated["days"]))
        saved = self.save("Recovered trip", updated)
        self.assertEqual(self.open(saved)["plan"]["days"], updated["days"])

    def test_restart_preserves_progress_skips_reservations_and_costs(self):
        delay = dict(completed=1, delay_minutes=45, spent_cents=750)
        a = self.client.post(f"/api/trips/{self.plan['id']}/days/1/replan", json=delay).json()["preview"]
        b = self.client.post(f"/api/trips/{a['id']}/days/2/regenerate",
                             json={"skip": ["morgan"]}).json()["preview"]
        first = self.save("  Winter's trip 🚇  ", b, 2)
        second = self.save("Original", self.plan)
        self.assertEqual(first["name"], "Winter's trip 🚇")
        self.store = TripStore(self.path, MIDTOWN)
        self.assertEqual(self.client.get("/api/saved-trips").json(), [second, first])
        with patch("tripwise.api.plan_trip", side_effect=AssertionError("Reopening must never plan")), \
             patch("tripwise.catalog.LocalProvider.load", side_effect=AssertionError("Use stored estimates")):
            restored = self.open(first)
            self.assertEqual(restored["saved"], first)
            self.assertEqual(restored["settings"], self.settings)
            self.assertEqual(restored["plan"] | {"id": b["id"]}, b)
            self.assertNotEqual(restored["plan"]["id"], b["id"])
            self.assertEqual(self.open(second)["plan"]["days"], self.plan["days"])
        self.assertEqual(restored["plan"]["total_cents"], 8050)
        repeated = self.client.post(f"/api/trips/{restored['plan']['id']}/days/1/replan",
                                    json=dict(completed=1, delay_minutes=5)).json()
        self.assertEqual(repeated["resume_minute"], 617)
        self.assertEqual(repeated["spent_cents"], 750)
        self.assertEqual(repeated["preview"]["total_cents"], 8050)

    def test_preview_is_private_until_explicit_update_and_copy_is_independent(self):
        original = self.save("Original", self.plan)
        copy = self.save("Copy", self.plan)
        preview = self.client.post(f"/api/trips/{self.plan['id']}/days/2/regenerate",
                                   json={"skip": ["morgan"]}).json()["preview"]
        self.assertEqual(self.open(original)["plan"]["days"], self.plan["days"])
        url = "/api/saved-trips/" + original["id"]
        payload = dict(name="Updated", plan_id=preview["id"], revision=1, selected_day=2)
        updated = self.client.put(url, json=payload)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["revision"], 2)
        self.assertEqual(self.client.put(url, json=payload).status_code, 409)
        self.assertEqual(self.client.delete(url + "?revision=1").status_code, 409)
        self.assertEqual(self.open(original)["plan"]["days"], preview["days"])
        self.assertEqual(self.open(copy)["plan"]["days"], self.plan["days"])
        self.assertEqual(self.client.delete(url + "?revision=2").status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, json=payload).status_code, 404)
        self.assertEqual(self.client.get("/api/saved-trips").json(), [copy])

    def test_catalog_changes_leave_saved_places_and_prices_alone(self):
        saved = self.save("Old prices", self.plan)
        data = json.loads(MIDTOWN.read_text())
        data["places"][0]["name"] = "New name"
        data["places"][0]["admission_cents"] = 9999
        seed = self.path.with_suffix(".json")
        seed.write_text(json.dumps(data))
        self.store = TripStore(self.path, seed)
        self.assertEqual(self.client.get("/api/places?on=2027-01-14").json()["places"][0]["name"], "New name")
        opened = self.open(saved)
        self.assertEqual(opened["catalogs"][0]["places"][0]["name"], "Grand Central Market")
        self.assertEqual(opened["plan"]["days"], self.plan["days"])
        delayed = self.client.post(f"/api/trips/{opened['plan']['id']}/days/1/replan",
                                   json=dict(completed=0, delay_minutes=1)).json()["preview"]
        self.assertEqual(delayed["days"][0]["stops"][0]["name"], "Grand Central Market")

    def test_no_untrusted_schedule_or_invalid_names(self):
        data = dict(name="Trip", plan_id=self.plan["id"])
        for bad in [{"name": " "}, {"name": "a"*81}, {"selected_day": 4}, {"total_cents": 0},
                    {"days": []}, {"plan_id": "unknown"}]:
            result = self.client.post("/api/saved-trips", json=data | bad)
            self.assertEqual(result.status_code, 404 if "plan_id" in bad else 422)
        self.assertEqual(self.client.get("/api/saved-trips").json(), [])

    def test_one_day_settings_and_free_time(self):
        settings = self.settings | dict(allowed_modes=["walk"], excluded=["morgan"], style="budget",
                                        days=[dict(must_visit=None, reservation=None)])
        single = self.client.post("/api/trips", json=settings).json()
        reopened = self.open(self.save("Walk", single))
        self.assertEqual(reopened["settings"], settings)
        self.assertEqual(reopened["plan"]["days"], single["days"])
        empty_day = self.client.post("/api/trips", json=self.settings | dict(
            ratings={"food": 5}, days=[{}, {}])).json()
        reopened = self.open(self.save("Free day", empty_day, 2))
        self.assertEqual(reopened["plan"]["days"][1]["stops"], [])
