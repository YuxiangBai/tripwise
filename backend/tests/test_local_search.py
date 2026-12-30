import unittest
from dataclasses import replace
from datetime import date
from itertools import permutations
from unittest.mock import patch

from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict, evaluate_route
from tripwise.local_search import SearchResult, _neighbors, day_candidates, interactive_day, optimize_day
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.scoring import STYLES, UNITS_PER_STAR, Scoring


def route(result):
    return [leg.visit.place.key for leg in result.schedule.legs]


class LocalSearchTests(unittest.TestCase):
    def setUp(self):
        self.places = {
            "A": Place("A", 35, 0, category="art"),
            "B": Place("B", 30, 0, category="history"),
            "C": Place("C", 30, 0, category="history"),
        }
        self.day = DayRequest(0, 60, 0)
        self.ratings = {"art": 5, "history": 4}

    def search(self, **kwargs):
        travel = {pair: [TravelOption("walk", 0)]
                  for pair in permutations(["start", *self.places], 2)}
        return optimize_day(self.day, "start", self.places, travel,
                            self.ratings, style=None, **kwargs)

    def test_one_for_two_escapes_greedy_choice(self):
        result = self.search()
        self.assertEqual(route(result.greedy), ["A"])
        self.assertEqual(result.greedy.score, 5 * UNITS_PER_STAR)
        self.assertEqual(route(result), ["B", "C"])
        self.assertEqual(result.score, 8 * UNITS_PER_STAR)
        self.assertEqual([step.move for step in result.improvements], ["one-for-two"])
        self.assertFalse(result.timed_out)

    def test_expansion_recovers_short_visits_outside_the_initial_ten(self):
        # Ten 35-minute galleries fill the shortlist. Only one can fit.
        places = {key: Place(key, 35, 0, category="art") for key in "ABCDEFGHIJ"}
        for key in "KLM":
            places[key] = Place(key, 30, 0, category="history")
        travel = {pair: [TravelOption("walk", 0)] for pair in permutations(["start", *places], 2)}
        day = replace(self.day, excluded=frozenset({"K"}))
        pool = day_candidates(day, "start", places, travel, self.ratings)
        fixed = optimize_day(day, "start", pool, travel, self.ratings, style=None)
        self.assertEqual(fixed.score, 5 * UNITS_PER_STAR)
        args = day, "start", places, travel, self.ratings
        expanded = interactive_day(*args, style=None)
        self.assertEqual(set(route(expanded)), {"L", "M"})
        self.assertEqual(expanded.score, 8 * UNITS_PER_STAR)
        with patch("tripwise.local_search.monotonic", side_effect=[0, 1]):
            interrupted = interactive_day(*args, style=None)
        self.assertTrue(interrupted.timed_out)
        self.assertEqual(interrupted.schedule, fixed.schedule)

    def test_one_for_two_checks_both_orders(self):
        self.places["C"] = replace(self.places["C"], closes_minute=30)
        self.assertEqual(route(self.search()), ["C", "B"])

    def test_more_points_cannot_justify_missing_reservation(self):
        tour = self.places["Tour"] = Place("Tour", 10, 0)
        self.day = DayRequest(0, 70, 0, reservation=Visit(tour, 59))
        result = self.search()
        self.assertEqual(route(result), ["A", "Tour"])
        self.assertEqual(result.improvements, ())
        # Moving the booking one minute later makes the replacement feasible.
        self.day = replace(self.day, reservation=Visit(tour, 60))
        self.assertEqual(route(self.search()), ["B", "C", "Tour"])

    def test_cannot_replace_required_visit_or_use_excluded_alternative(self):
        self.day = replace(self.day, must_visit="A")
        self.assertEqual(route(self.search()), ["A"])
        self.day = DayRequest(0, 60, 0, excluded=frozenset({"B"}))
        self.assertEqual(route(self.search()), ["A"])

    def test_cannot_exceed_budget_by_one_cent(self):
        self.places["B"] = replace(self.places["B"], admission_cents=1)
        self.assertEqual(route(self.search()), ["A"])

    def test_one_for_one_can_improve_a_short_expensive_choice(self):
        self.places["A"] = Place("A", 20, 0, category="history")
        self.places["B"] = Place("B", 60, 0, category="art")
        del self.places["C"]
        result = self.search()
        self.assertEqual(route(result.greedy), ["A"])
        self.assertEqual(route(result), ["B"])
        self.assertEqual(result.improvements[0].move, "replace")

    def test_no_change_for_equal_scores(self):
        self.day = DayRequest(0, 30, 0)
        result = self.search()
        self.assertEqual(result.score, 4 * UNITS_PER_STAR)
        self.assertEqual(result.improvements, ())
        self.assertEqual(result.schedule, result.greedy.schedule)

    def test_empty_and_impossible_requests(self):
        self.ratings = {}
        self.assertEqual(route(self.search()), [])
        self.day = replace(self.day, must_visit="closed")
        self.assertIsInstance(self.search(), Conflict)

    def test_time_limit_returns_a_complete_schedule(self):
        result = self.search(time_limit=0)
        self.assertTrue(result.timed_out)
        self.assertEqual(result.evaluated, 0)
        self.assertEqual(result.schedule, result.greedy.schedule)
        with self.assertRaises(ValueError):
            self.search(time_limit=-1)

    def test_deadline_keeps_best_candidate_from_partial_pass(self):
        self.places = {"A": Place("A", 20, 0, category="history"),
                       "B": Place("B", 60, 0, category="art"),
                       "C": Place("C", 60, 0, category="art")}
        # Clock expires just after the first improving replacement is evaluated.
        with patch("tripwise.local_search.monotonic", side_effect=[0] * 6 + [2]):
            result = self.search(time_limit=1)
        self.assertTrue(result.timed_out)
        self.assertEqual(route(result), ["B"])

    def test_reordering_moves_cover_four_stops(self):
        order = tuple(Place(key, 10, 0) for key in "ABCD")
        edits = {(move, "".join(p.key for p in trial))
                 for move, trial in _neighbors(order, (), [])}
        self.assertIn(("swap", "DBCA"), edits)
        self.assertIn(("relocate", "BCDA"), edits)
        self.assertIn(("2-opt", "DCBA"), edits)

    def test_midtown_improvements_are_strict_and_reproducible(self):
        origin, places, travel = load_midtown(date(2027, 1, 14))
        day = DayRequest(540, 1080, 12000, must_visit="bryant", reservation=Visit(places["moma"], 900))
        ratings = {"museums": 5, "nature": 4, "history": 4, "architecture": 3,
                   "landmarks": 3, "food": 3, "entertainment": 2, "shopping": 1}
        moves = set()
        for style in STYLES:
            with self.subTest(style=style):
                result = optimize_day(day, origin, places, travel, ratings, style=style)
                self.assertIsInstance(result, SearchResult)
                scoring = Scoring(day, ratings, style)
                previous = result.greedy.score
                for step in result.improvements:
                    moves.add(step.move)
                    self.assertGreater(step.score, previous)
                    previous = step.score
                    stops = [places[key] for key in route(step)]
                    self.assertEqual(step.schedule, evaluate_route(
                        day, origin, stops, travel, penalty=scoring.penalty))
                    self.assertEqual(step.score, scoring.score(step.schedule))
                self.assertEqual(result.score, previous)
                self.assertIn(day.reservation, [leg.visit for leg in result.schedule.legs])
                self.assertIn("bryant", route(result))
                self.assertLessEqual(result.schedule.total_cents, day.budget_cents)
                self.assertLessEqual(result.schedule.finish_minute(day), day.end_minute)
        self.assertTrue(moves)
