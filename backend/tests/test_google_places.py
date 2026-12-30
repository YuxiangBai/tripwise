import os
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from tripwise.google_places import resolve_origin


class GoogleOriginTests(unittest.TestCase):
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
            place["addressComponents"][1]["longText"] = "Nassau County"
            with self.assertRaises(HTTPException) as err:
                resolve_origin("google:example")
            self.assertEqual(err.exception.status_code, 422)
            get.side_effect = httpx.ConnectTimeout("timeout")
            with self.assertRaises(HTTPException) as err:
                resolve_origin("google:example")
            self.assertEqual(err.exception.status_code, 503)
