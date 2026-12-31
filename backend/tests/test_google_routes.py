import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from unittest.mock import Mock, patch

import httpx

from tripwise import google_quota
from tripwise.feasibility import Conflict, evaluate_route
from tripwise.google_routes import NYC, RouteChecks, check_day
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.trip import PlannedDay


class BookingRouteTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("tripwise.google_quota._paused_until", clear=True))
        self.optional = Place("Cafe", 20, 0)
        self.booked = Place("Museum", 20, 0)
        walk = TravelOption("walk", 5)
        self.table = {edge: [walk] for edge in [
            ("Home", "Cafe"), ("Cafe", "Museum"), ("Home", "Museum")]}
        request = DayRequest(600, 800, 1000, reservation=Visit(self.booked, 650))
        local = evaluate_route(request, "Home", [self.optional, self.booked], self.table)
        self.day = PlannedDay(date.today(), request, local, 0)
        points = [dict(id=name, lat=40.7, lon=-74) for name in ["Home", "Cafe", "Museum"]]
        self.provider = Mock()
        self.provider.for_day.return_value = dict(origin=points[0], places=points[1:])
        self.provider.load.return_value = ("Home", {}, self.table)
        self.client = Mock()
        self.checks = RouteChecks("test", self.client)

    def mock_times(self, *durations):
        self.client.post.side_effect = [
            httpx.Response(200, request=httpx.Request("POST", "https://example.org"),
                           json={"routes": [{"duration": f"{minutes * 60}s"}]})
            for minutes in durations]

    def test_tight_booking_rechecks_direct_route_after_dropping_cafe(self):
        self.mock_times(5, 40, 20)
        result = check_day(self.day, 1000, self.provider, self.checks)
        self.assertEqual(result.route_omissions, ("Cafe",))
        leg, = result.schedule.legs
        self.assertEqual((leg.arrival_minute, leg.wait_minutes, leg.travel.source), (620, 30, "google"))

    def test_must_see_is_preserved_on_conflict(self):
        day = replace(self.day, request=replace(self.day.request, must_visit="Cafe"))
        self.mock_times(5, 40)
        result = check_day(day, 1000, self.provider, self.checks)
        self.assertIsInstance(result, Conflict)
        self.assertIn("Misses the reservation by 15 min", result.reasons[0])

    def test_failed_google_lookup_keeps_local_schedule(self):
        self.client.post.side_effect = httpx.ConnectTimeout("offline")
        result = check_day(self.day, 1000, self.provider, self.checks)
        self.assertEqual(result, self.day)
        self.client.post.assert_called_once()

    def test_quota_rejection_stops_calls_and_preserves_local_booking(self):
        self.client.post.return_value = httpx.Response(429, request=httpx.Request("POST", "https://example.org"))
        result = check_day(self.day, 1000, self.provider, self.checks)
        self.assertEqual(result, self.day)
        self.client.post.assert_called_once()

    def test_routes_resume_after_retry_after_and_leave_places_available(self):
        origin, destination = dict(id="A", lat=40, lon=-74), dict(id="B", lat=41, lon=-74)
        option = TravelOption("walk", 15)
        request = httpx.Request("POST", "https://example.org")
        self.client.post.side_effect = [
            httpx.Response(429, request=request, headers={"Retry-After": "60"}),
            httpx.Response(200, request=request, json={"routes": [{"duration": "600s"}]})]
        with patch("tripwise.google_quota.monotonic") as clock:
            for second, source in [(100, "local"), (159, "local"), (160, "google")]:
                clock.return_value = second
                checks = RouteChecks("test", self.client)
                self.assertEqual(checks.estimate(origin, destination, self.day.on, 600, option).source, source)
                self.assertFalse(google_quota.paused("places", "test"))
        self.assertEqual(self.client.post.call_count, 2)

    def test_subway_includes_wait_and_walk_after_last_train(self):
        depart = datetime(2030, 1, 3, 10, tzinfo=NYC)
        walk = {"travelMode": "WALK", "staticDuration": "120s"}
        subway = {"travelMode": "TRANSIT", "transitDetails": {
            "transitLine": {"vehicle": {"type": "SUBWAY"}},
            "stopDetails": {"arrivalTime": (depart + timedelta(minutes=25)).isoformat()}}}
        route = {"duration": "1200s", "legs": [{"steps": [walk, subway, walk]}]}
        option = RouteChecks.parse(route, TravelOption("subway", 15, 300), depart)
        self.assertEqual((option.minutes, option.access_walk_minutes, option.fare_cents), (27, 4, 300))
