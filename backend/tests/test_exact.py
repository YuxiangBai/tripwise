import unittest
from itertools import permutations
from random import Random
from unittest.mock import patch

from tripwise.exact import solve_exact
from tripwise.feasibility import Conflict, Schedule, evaluate_route
from tripwise.greedy import candidate_stops
from tripwise.local_search import optimize_day
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.scoring import Scoring, STYLES


def reference(day, places, travel, ratings, style):
    """Independent cross-check using the planner's fixed-order evaluator."""
    required, optional = candidate_stops(day, places, ratings)
    candidates = [places[k] for k in required] + optional
    scoring = Scoring(day, ratings, style)
    best = None
    for size in range(1, len(candidates) + 1):
        for order in permutations(candidates, size):
            route = evaluate_route(day, "start", order, travel, penalty=scoring.penalty)
            if isinstance(route, Schedule):
                value = scoring.score(route)
                if best is None or value > best:
                    best = value
    return 0 if best is None and not required else best


class ExactTests(unittest.TestCase):
    def setUp(self):
        self.places = {k: Place(k, 10, 0) for k in "ABC"}
        self.travel = {pair: [TravelOption("walk", 0)] for pair in permutations(["start", *"ABC"], 2)}
        self.args = ("start", self.places, self.travel, {"other": 1})

    def test_pruning_skips_tied_orders(self):
        day = DayRequest(0, 30, 0)
        plain = solve_exact(day, *self.args)
        bounded = solve_exact(day, *self.args, prune=True)
        self.assertEqual(plain.explored, 1 + 3 + 6 + 6)
        self.assertEqual(plain.score, 30000)
        self.assertEqual(plain.score, bounded.score)
        self.assertGreater(bounded.pruned, 0)
        self.assertLess(bounded.explored, plain.explored)

    def test_stop_early_when_an_extra_visit_hurts(self):
        self.places["B"] = Place("B", 10, 2000)
        day = DayRequest(0, 30, 2000, excluded=frozenset("C"))
        for prune in (False, True):
            result = solve_exact(day, *self.args, style="budget", prune=prune)
            self.assertEqual(result.score, 10000)
            self.assertEqual([leg.visit.place.key for leg in result.schedule.legs], ["A"])

    def test_mandatory_stop_can_come_after_an_optional_visit(self):
        del self.travel["start", "A"]
        day = DayRequest(0, 30, 0, must_visit="A", reservation=Visit(self.places["A"], 10))
        for prune in (False, True):
            result = solve_exact(day, *self.args, prune=prune)
            self.assertEqual(result.score, 20000)
            self.assertEqual(result.schedule.legs[1].visit, day.reservation)

    def test_impossible_commitments_and_empty_day(self):
        for prune in (False, True):
            for day in (DayRequest(0, 5, 0, must_visit="A"), DayRequest(0, 30, 0, must_visit="D"),
                        DayRequest(0, 30, 0, must_visit="B", excluded=frozenset("B"))):
                result = solve_exact(day, *self.args, prune=prune)
                self.assertFalse(result.optimal)
                self.assertIsNone(result.score)
            result = solve_exact(DayRequest(0, 5, 0), *self.args, prune=prune)
            self.assertEqual(result.schedule, Schedule())
            self.assertEqual(result.score, 0)

    def test_timeout_keeps_only_a_valid_incumbent(self):
        for prune in (False, True):
            with patch("tripwise.exact.monotonic", side_effect=[0, 0, 0, 1]):
                result = solve_exact(DayRequest(0, 30, 0), *self.args, time_limit=1, prune=prune)
            self.assertTrue(result.timed_out)
            self.assertFalse(result.optimal)
            self.assertEqual(result.score, 10000)
        with self.assertRaises(ValueError):
            solve_exact(DayRequest(0, 30, 0), *self.args, time_limit=-1)

    def test_seeded_cases_match_fixed_order_evaluator(self):
        rnd = Random(42)
        for i in range(48):
            style = [None, *STYLES][i % 6]
            places = {k: Place(k, rnd.randint(5, 20), rnd.randrange(0, 2200, 100),
                               rnd.randint(0, 20), rnd.randint(40, 90), category=k) for k in "ABCD"}
            travel = {pair: [TravelOption("walk", rnd.randint(5, 20)),
                             TravelOption("taxi", rnd.randint(2, 10), 800),
                             TravelOption("subway", 10, 300, 4)]
                      for pair in permutations(["start", *places], 2)}
            ratings = {key: rnd.randint(0, 5) for key in places}
            day = DayRequest(0, 80, rnd.randint(1500, 7000),
                             allowed_modes=rnd.choice([frozenset(["walk", "subway"]),
                                                       frozenset(["taxi", "walk", "subway"])]),
                             must_visit=rnd.choice(["A", None]),
                             reservation=rnd.choice([None, Visit(places["B"], 35)]),
                             stop_limit=rnd.choice([2, 3, None]))
            expected = reference(day, places, travel, ratings, style)
            args = day, "start", places, travel, ratings
            with self.subTest(case=i, style=style):
                for prune in (False, True):
                    self.assertEqual(solve_exact(*args, style=style, prune=prune).score, expected)
                local = optimize_day(*args, style=style)
                if not isinstance(local, Conflict):
                    self.assertGreaterEqual(local.score, local.greedy.score)
                    self.assertLessEqual(local.score, expected)
