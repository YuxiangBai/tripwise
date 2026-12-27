import unittest
from dataclasses import replace

from examples.check_route import check_afternoon
from tripwise.feasibility import Conflict, Schedule, evaluate_route
from tripwise.models import DayRequest, Place, TravelOption, Visit


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.day = DayRequest(start_minute=540, end_minute=660, budget_cents=1300)
        self.museum = Place("Museum", 60, 1000, opens_minute=600, closes_minute=660)
        self.travel = {("Hotel", "Museum"): [TravelOption("subway", 20, 300)]}

    def test_wait_then_finish_at_closing_and_spend_exact_budget(self):
        result = evaluate_route(self.day, "Hotel", [self.museum], self.travel)
        self.assertIsInstance(result, Schedule)
        self.assertEqual(result.travel_minutes, 20)
        self.assertEqual(result.wait_minutes, 40)
        self.assertEqual(result.legs[0].visit.start_minute, 600)
        self.assertEqual(result.legs[0].visit.end_minute, 660)
        self.assertEqual(result.total_cents, 1300)

    def test_one_minute_after_closing(self):
        museum = replace(self.museum, closes_minute=659)
        result = evaluate_route(self.day, "Hotel", [museum], self.travel)
        self.assertIn("1 min after closing", result.reasons[0])

    def test_one_minute_past_day_end(self):
        day = replace(self.day, end_minute=659)
        result = evaluate_route(day, "Hotel", [self.museum], self.travel)
        self.assertIn("exceeds the day by 1 min", result.reasons[0])

    def test_one_cent_over_budget(self):
        day = replace(self.day, budget_cents=1299)
        result = evaluate_route(day, "Hotel", [self.museum], self.travel)
        self.assertIn("Over budget by $0.01", result.reasons[0])

    def test_reservation_before_opening(self):
        day = replace(self.day, reservation=Visit(self.museum, 599))
        result = evaluate_route(day, "Hotel", [self.museum], self.travel)
        self.assertIn("before opening", result.reasons[0])

    def test_lunch_delay_boundary(self):
        for delay in (0, 40):
            result = check_afternoon(delay, include_gallery=True)
            self.assertIsInstance(result, Schedule)
            self.assertEqual(result.legs[-1].visit.start_minute, 15 * 60)
            self.assertEqual(result.wait_minutes, 40 - delay)

        for delay in (41, 45):
            conflict = check_afternoon(delay, include_gallery=True)
            self.assertIsInstance(conflict, Conflict)
            self.assertEqual(conflict.place_name, "Reserved tour")
            self.assertIn(f"Misses the reservation by {delay - 40} min", conflict.reasons[0])

        direct = check_afternoon(45, include_gallery=False)
        self.assertEqual(direct.legs[0].arrival_minute, 13 * 60 + 55)
        self.assertEqual(direct.wait_minutes, 65)

    def test_missing_commitments_and_excluded_or_repeated_places(self):
        cases = [
            (replace(self.day, must_visit="Museum"), [], "Missing required visit"),
            (replace(self.day, reservation=Visit(self.museum, 600)), [], "Missing reservation"),
            (replace(self.day, excluded=frozenset({"Museum"})), [self.museum], "excluded"),
            (self.day, [self.museum, self.museum], "Duplicate"),
        ]
        for day, stops, expected in cases:
            with self.subTest(expected):
                result = evaluate_route(day, "Hotel", stops, self.travel)
                self.assertEqual(result.place_name, "Museum")
                self.assertIn(expected, result.reasons[0])

    def test_empty_route_with_no_commitments(self):
        self.assertEqual(evaluate_route(self.day, "Hotel", [], {}), Schedule())

    def test_missing_direction_is_not_a_free_ride(self):
        reverse = {("Museum", "Hotel"): [TravelOption("walk", 20)]}
        result = evaluate_route(self.day, "Hotel", [self.museum], reverse)
        self.assertIn("No allowed travel", result.reasons[0])


class TravelChoiceTests(unittest.TestCase):
    def test_only_subway_fits_both_deadline_and_budget(self):
        tour = Place("Tour", 60, 0)
        day = DayRequest(540, 720, 1000, reservation=Visit(tour, 560))
        travel = {("Hotel", "Tour"): [
            TravelOption("walk", 30),
            TravelOption("subway", 18, 300),
            TravelOption("taxi", 12, 2200),
        ]}
        result = evaluate_route(day, "Hotel", [tour], travel)
        self.assertEqual(result.legs[0].travel.mode, "subway")
        self.assertEqual(result.wait_minutes, 2)

        restricted = replace(day, allowed_modes=frozenset({"walk", "taxi"}))
        conflict = evaluate_route(restricted, "Hotel", [tour], travel)
        self.assertIsInstance(conflict, Conflict)
        self.assertEqual(len(conflict.reasons), 2)

        rush = replace(day, budget_cents=2200, reservation=Visit(tour, 552))
        result = evaluate_route(rush, "Hotel", [tour], travel)
        self.assertEqual(result.legs[0].travel.mode, "taxi")
        self.assertEqual(result.wait_minutes, 0)

    def test_later_stop_can_require_a_faster_or_cheaper_first_leg(self):
        park = Place("Park", 10, 0)
        tour = Place("Tour", 30, 500)
        travel = {
            ("Hotel", "Park"): [TravelOption("walk", 30), TravelOption("taxi", 10, 1000)],
            ("Park", "Tour"): [TravelOption("walk", 10)],
        }
        # The taxi reaches the tour at 570, walking at 590. Both reach the park.
        for booked, budget, expected in [(570, 1500, "taxi"), (590, 1000, "walk"),
                                         (590, 1500, "walk")]:
            with self.subTest(booked=booked, budget=budget):
                day = DayRequest(540, 720, budget, reservation=Visit(tour, booked))
                result = evaluate_route(day, "Hotel", [park, tour], travel)
                self.assertEqual(result.legs[0].travel.mode, expected)
                self.assertEqual(result.legs[-1].visit.start_minute, booked)
