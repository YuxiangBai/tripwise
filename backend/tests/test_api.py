import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from tripwise.api import app
from tripwise.models import Place, TravelOption


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.request = dict(on="2027-01-14", start_minute=540, end_minute=1080,
                            budget_cents=12000, ratings={"nature": 4, "museums": 5},
                            must_visit="bryant", reservation={"place_id": "moma", "start_minute": 900})

    def test_catalog_has_coordinates_and_day_specific_hours(self):
        data = self.client.get("/api/places?on=2027-01-11").json()
        places = {p["id"]: p for p in data["places"]}
        self.assertEqual(len(places), 9)
        self.assertIsNone(places["morgan"]["hours"])
        self.assertIsInstance(places["moma"]["lat"], float)

    def test_invalid_request(self):
        for invalid in [{"budget_cents": -1}, {"end_minute": 540}, {"allowed_modes": []},
                        {"style": "surprise"}, {"ratings": {"food": 6}}, {"excluded": ["bryant"]},
                        {"must_visit": "unknown"}, {"ratings": {"invented": 1}}]:
            with self.subTest(invalid):
                response = self.client.post("/api/plans", json=self.request | invalid)
                self.assertEqual(response.status_code, 422)

    def test_closed_or_unaffordable_booking(self):
        for invalid in [{"budget_cents": 10}, {"must_visit": "morgan", "on": "2027-01-11"}]:
            response = self.client.post("/api/plans", json=self.request | invalid)
            self.assertEqual(response.status_code, 409)
            self.assertTrue(response.json()["detail"]["reasons"])

    def test_plan_and_preview(self):
        response = self.client.post("/api/plans", json=self.request)
        self.assertEqual(response.status_code, 201)
        plan = response.json()
        self.assertIn("bryant", [p["place_id"] for p in plan["stops"]])
        self.assertEqual(next(p["start_minute"] for p in plan["stops"] if p["place_id"] == "moma"), 900)
        path = f"/api/plans/{plan['id']}/replan"
        change = self.client.post(path, json={"completed": 1, "delay_minutes": 5}).json()
        self.assertEqual(change["preview"]["stops"][0], plan["stops"][0])
        self.assertNotEqual(change["preview"]["id"], plan["id"])
        unchanged = self.client.post(path, json={"completed": 0, "delay_minutes": 0}).json()
        self.assertEqual(unchanged["preview"]["stops"], plan["stops"])
        new_path = f"/api/plans/{change['preview']['id']}/replan"
        repeated = self.client.post(new_path, json={"completed": 1, "delay_minutes": 3}).json()
        self.assertEqual(repeated["resume_minute"], change["resume_minute"] + 3)
        for count in (0, 100):
            self.assertEqual(self.client.post(new_path, json={"completed": count, "delay_minutes": 0}).status_code, 422)

    def test_missing_snapshot(self):
        response = self.client.post("/api/plans/expired/replan", json={"completed": 1, "delay_minutes": 0})
        self.assertEqual(response.status_code, 404)

    @patch("tripwise.api.load_midtown")
    def test_lunch_example_through_http(self, load):
        # Same 60-minute gallery and 3 PM tour as the Python example.
        places = {"moma": Place("Tour", 60, 2500, place_id="moma"),
                  "mad": Place("Gallery", 60, 0, closes_minute=900, category="museums", place_id="mad")}
        walk = [TravelOption("walk", 10)]
        load.return_value = ("lunch", places, {("lunch", "mad"): walk, ("mad", "moma"): walk,
                                                ("lunch", "moma"): walk, ("moma", "mad"): walk})
        request = self.request | {"start_minute": 780, "must_visit": None}
        plan = self.client.post("/api/plans", json=request).json()
        self.assertEqual(len(plan["stops"]), 2)
        preview = self.client.post(f"/api/plans/{plan['id']}/replan",
                                   json={"completed": 0, "delay_minutes": 45}).json()
        self.assertIn("by 5 min", preview["reasons"][0])
        self.assertEqual([p["place_id"] for p in preview["preview"]["stops"]], ["moma"])

    def trip_request(self, count=3):
        data = self.request.copy()
        days = [{} for _ in range(count)]
        days[-1]["reservation"] = data.pop("reservation")
        days[0]["must_visit"] = data.pop("must_visit")
        return data | {"days": days}

    def test_create_trip(self):
        for n in (1, 3, 5):
            response = self.client.post("/api/trips", json=self.trip_request(n))
            self.assertEqual(response.status_code, 201)
            trip = response.json()
            self.assertEqual(len(trip["days"]), n)
            self.assertEqual(trip["days"][-1]["on"], f"2027-01-{13+n}")
            ids = [s["place_id"] for d in trip["days"] for s in d["stops"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertIn("moma", [s["place_id"] for s in trip["days"][-1]["stops"]])
            self.assertEqual(trip["total_cents"], sum(d["total_cents"] for d in trip["days"]))
            self.assertEqual(trip["total_cents"] + trip["remaining_cents"], 12000)
            self.assertGreaterEqual(trip["remaining_cents"], 0)

    def test_trip_progress_and_invalid_day(self):
        trip = self.client.post("/api/trips", json=self.trip_request()).json()
        path = f"/api/trips/{trip['id']}/days"
        delay = dict(completed=1, delay_minutes=10, spent_cents=1000)
        for day in (0, 4):
            self.assertEqual(self.client.post(f"{path}/{day}/replan", json=delay).status_code, 422)
        reply = self.client.post(f"{path}/1/replan", json=delay).json()
        updated = reply["preview"]
        self.assertEqual(updated["days"][1:], trip["days"][1:])
        self.assertNotEqual(updated["id"], trip["id"])
        self.assertEqual(updated["spent_cents"], 1000)
        self.assertEqual(updated["pending_cents"] + 1000, updated["total_cents"])
        self.assertEqual(updated["days"][0]["completed"], 1)
        self.assertEqual(updated["days"][0]["stops"][0], trip["days"][0]["stops"][0])

    def test_trip_validation_and_free_time(self):
        request = self.trip_request()
        for invalid in ({"days": []}, {"days": [{}] * 6}, {"on": "9999-12-31"},
                        {"days": [{"must_visit": "unknown"}]}):
            self.assertEqual(self.client.post("/api/trips", json=request | invalid).status_code, 422)
        duplicate = [{"must_visit": "moma"}, {"reservation": self.request["reservation"]}]
        self.assertEqual(self.client.post("/api/trips", json=request | {"days": duplicate}).status_code, 409)
        free = self.client.post("/api/trips", json=request | {"days": [{}, {}], "ratings": {"food": 5}})
        self.assertEqual(free.json()["days"][1]["stops"], [])
