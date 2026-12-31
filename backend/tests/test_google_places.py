import os
import unittest
from unittest.mock import patch
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Barrier

import httpx
from fastapi import HTTPException

from tripwise.google_places import resolve_origin


class GoogleOriginTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("tripwise.google_quota._paused_until", clear=True))

    def test_five_days_share_one_hotel_lookup(self):
        # Keep the upstream lookup outstanding until the other four days join it.
        joined = Barrier(5)
        class PendingLookup(Future):
            def result(self):
                joined.wait(timeout=3)
                return super().result(timeout=3)
        hotel = {"id": "google:shared", "name": "Hotel"}
        def lookup_hotel(*_):
            joined.wait(timeout=3)
            return hotel
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="demo"), patch.dict("tripwise.google_places._recent", clear=True):
            with patch("tripwise.google_places.Future", PendingLookup), patch("tripwise.google_places._lookup", side_effect=lookup_hotel) as lookup:
                with ThreadPoolExecutor(5) as pool:
                    results = list(pool.map(resolve_origin, ["google:shared"] * 5))
                self.assertEqual(results, [hotel] * 5)
                lookup.assert_called_once()

    def test_expired_location_during_quota_error_requires_a_new_selection(self):
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="demo"), patch("tripwise.google_places.httpx.get") as get:
            get.return_value = httpx.Response(429, request=httpx.Request("GET", "https://example.org"))
            with patch.dict("tripwise.google_places._recent", {("demo", "expired"): (0, {"name": "Old location"})}):
                with self.assertRaises(HTTPException) as err:
                    resolve_origin("google:expired")
                self.assertEqual(err.exception.status_code, 503)
                with self.assertRaises(HTTPException):
                    resolve_origin("google:another")
                get.assert_called_once()

    def test_unreadable_location_suggests_the_local_list(self):
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="test"), patch("tripwise.google_places.httpx.get") as get:
            for payload in [None, {}, {"addressComponents": None}, {"addressComponents": [], "location": {}}]:
                with self.subTest(payload=payload):
                    get.return_value.json.return_value = payload
                    with self.assertRaises(HTTPException) as error:
                        resolve_origin("google:incomplete")
                    self.assertEqual(error.exception.status_code, 503)
                    self.assertIn("TripWise list", error.exception.detail)

    def test_resolves_selected_place_and_rejects_neighboring_county(self):
        place = {
            "addressComponents": [
                {"types": ["administrative_area_level_1"], "shortText": "NY"},
                {"types": ["administrative_area_level_2"], "longText": "Kings County"},
            ],
            "location": {"latitude": 40.68, "longitude": -73.97},
            "displayName": {"text": "Test hotel"},
        }
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="test"), patch("tripwise.google_places.httpx.get") as get:
            get.return_value.json.return_value = place
            origin = resolve_origin("google:example")
            self.assertEqual((origin["name"], origin["borough"], origin["lat"]), ("Test hotel", "Brooklyn", 40.68))
            self.assertEqual(resolve_origin("google:example"), origin)
            get.assert_called_once()
            place["addressComponents"][1]["longText"] = "Nassau County"
            with self.assertRaises(HTTPException) as err:
                resolve_origin("google:another")
            self.assertEqual(err.exception.status_code, 422)
            get.side_effect = httpx.ConnectTimeout("timeout")
            with self.assertRaises(HTTPException) as err:
                resolve_origin("google:another")
            self.assertEqual(err.exception.status_code, 503)
