import os
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from tripwise.google_places import resolve_origin


class GoogleOriginTests(unittest.TestCase):
    def test_expired_location_during_quota_error_requires_a_new_selection(self):
        with patch.dict(os.environ, TRIPWISE_GOOGLE_MAPS_KEY="demo"), patch("tripwise.google_places.httpx.get") as get:
            get.return_value = httpx.Response(429, request=httpx.Request("GET", "https://example.org"))
            with patch.dict("tripwise.google_places._recent", {("demo", "expired"): (0, {"name": "Old location"})}):
                with self.assertRaises(HTTPException) as err:
                    resolve_origin("google:expired")
                self.assertEqual(err.exception.status_code, 503)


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
