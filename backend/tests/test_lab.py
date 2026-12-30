import unittest

from fastapi.testclient import TestClient

from tripwise.api import app
from tripwise.lab import gap_percent


class LabTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_puzzle_scores_and_gaps(self):
        data = self.client.get("/api/lab").json()
        self.assertEqual(data["optimum"], 8)
        rows = data["rows"]
        self.assertEqual([r["score"] for r in rows], [5, 8, 8, 8])
        self.assertEqual([r["gap_percent"] for r in rows], [37.5, 0, 0, 0])
        self.assertEqual([leg["name"] for leg in rows[1]["route"]], ["Garden", "Library"])
        for row in rows:
            self.assertGreaterEqual(row["runtime_ms"], 0)
            self.assertEqual(row["travel_minutes"], 0)
            self.assertEqual(row["total_cents"], 0)

    def test_timeout_has_no_proof_or_gap(self):
        data = self.client.get("/api/lab?scenario=full-day&limit_ms=0").json()
        self.assertIsNone(data["optimum"])
        for row in data["rows"]:
            self.assertIsNone(row["gap_percent"])
        for row in data["rows"][2:]:
            self.assertEqual(row["status"], "timed_out")
            self.assertIsNone(row["score"])
            self.assertEqual(row["route"], [])

    def test_midtown_balanced_with_booking(self):
        data = self.client.get("/api/lab?scenario=midtown&limit_ms=2000").json()
        greedy, local, plain, bounded = data["rows"]
        self.assertLess(greedy["score"], local["score"])
        self.assertLess(local["score"], data["optimum"])
        self.assertEqual(plain["status"], "optimal")
        self.assertEqual(bounded["score"], plain["score"])
        self.assertLess(bounded["explored"], plain["explored"])
        for row in data["rows"]:
            self.assertLessEqual(row["total_cents"], 6500)
            booking = next(leg for leg in row["route"] if leg["name"] == "Museum of Modern Art")
            self.assertEqual(booking["start_minute"], 900)

    def test_invalid_parameters(self):
        for query in ("scenario=any", "style=unknown", "limit_ms=-1", "limit_ms=2001"):
            self.assertEqual(self.client.get("/api/lab?" + query).status_code, 422)

    def test_no_division_by_zero_or_negative_optimum(self):
        for score in (0, -1, None):
            self.assertIsNone(gap_percent(-2, score))
