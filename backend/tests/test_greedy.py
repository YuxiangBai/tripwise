import unittest
from dataclasses import replace
from datetime import date
from itertools import permutations, product

from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict, evaluate_route
from tripwise.greedy import Plan, plan_day
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.scoring import STYLES, UNITS_PER_STAR, Scoring


def free_travel(places):
    return {pair: [TravelOption("walk", 0)] for pair in permutations(["start", *places], 2)}


def route(plan):
    return [leg.visit.place.key for leg in plan.schedule.legs]


class InsertionTests(unittest.TestCase):
    def test_greedy_counterexample(self):
        places = {
            "A": Place("A", 35, 0, category="art"),
            "B": Place("B", 30, 0, category="history"),
            "C": Place("C", 30, 0, category="history"),
        }
        travel = free_travel(places)
        day = DayRequest(0, 60, 0)
        ratings = {"art": 5, "history": 4}
        greedy = plan_day(day, "start", places, travel, ratings, style=None)
        alternative = evaluate_route(day, "start", [places["B"], places["C"]], travel)

        self.assertEqual(route(greedy), ["A"])
        self.assertEqual(greedy.score, 5 * UNITS_PER_STAR)
        self.assertEqual(Scoring(day, ratings, None).score(alternative), 8 * UNITS_PER_STAR)

    def test_try_both_orders_and_insert_inside_wait(self):
        places = {
            "early": Place("early", 15, 0, closes_minute=15),
            "late": Place("late", 15, 0, opens_minute=60),
            "extra": Place("extra", 20, 0, category="art"),
        }
        day = DayRequest(0, 75, 0, must_visit="late", reservation=Visit(places["early"], 0))
        result = plan_day(day, "start", places, free_travel(places), {"art": 5})
        self.assertEqual(route(result), ["early", "extra", "late"])
        self.assertEqual(result.insertions[0].added_minutes, 0)
        self.assertEqual(result.insertions[0].position, 1)

    def test_unavailable_excluded_and_incompatible_commitments(self):
        places = {"A": Place("A", 40, 0), "B": Place("B", 40, 0)}
        day = DayRequest(0, 60, 0, must_visit="A")
        for request in (replace(day, must_visit="closed"),
                        replace(day, excluded=frozenset({"A"})),
                        replace(day, reservation=Visit(places["B"], 10))):
            with self.subTest(day=request):
                result = plan_day(request, "start", places, free_travel(places), {})
                self.assertIsInstance(result, Conflict)

    def test_required_booking_once_and_excluded_optional_stop(self):
        places = {"A": Place("A", 10, 0), "B": Place("B", 10, 0)}
        day = DayRequest(0, 60, 0, must_visit="A", excluded=frozenset({"B"}),
                         reservation=Visit(places["A"], 20))
        result = plan_day(day, "start", places, free_travel(places), {"other": 5})
        self.assertEqual(route(result), ["A"])
        self.assertEqual(result.schedule.wait_minutes, 20)

    def test_interests_change_the_stop_and_zero_ratings_are_skipped(self):
        places = {k: Place(k, 40, 0, category=k) for k in ("art", "food")}
        day = DayRequest(0, 60, 0)
        for ratings, expected in [({"food": 5, "art": 2}, ["food"]),
                                  ({"food": 1, "art": 5}, ["art"]), ({"food": 0}, [])]:
            plan = plan_day(day, "start", places, free_travel(places), ratings)
            self.assertEqual(route(plan), expected)

    def test_can_offer_a_rated_visit_even_if_penalties_outweigh_interest(self):
        places = {"A": Place("A", 10, 2500)}
        plan = plan_day(DayRequest(0, 60, 2500), "start", places, free_travel(places),
                        {"other": 1}, style="budget")
        self.assertEqual(route(plan), ["A"])


class StyleTests(unittest.TestCase):
    def test_style_pruning_matches_all_transport_combinations(self):
        # With a fixed mode per leg there is only one path, so nothing to prune.
        places = [Place(name, 15, 100) for name in ("A", "B", "C")]
        day = DayRequest(0, 120, 1400, reservation=Visit(places[-1], 100))
        options = [TravelOption("walk", 30), TravelOption("subway", 15, 300, 5),
                   TravelOption("taxi", 10, 1000)]
        travel = {("start", "A"): options, ("A", "B"): options, ("B", "C"): options}
        feasible = []
        for modes in product(options, repeat=3):
            fixed = {pair: [leg] for pair, leg in zip(travel, modes)}
            result = evaluate_route(day, "start", places, fixed)
            if not isinstance(result, Conflict):
                feasible.append(result)

        for style in STYLES:
            with self.subTest(style=style):
                scoring = Scoring(day, {}, style)
                best = evaluate_route(day, "start", places, travel, penalty=scoring.penalty)
                self.assertEqual(scoring.penalty(best), min(map(scoring.penalty, feasible)))

    def test_faster_taxi_only_when_affordable_and_preferred(self):
        places = {"A": Place("A", 30, 0)}
        options = [TravelOption("subway", 25, 300), TravelOption("taxi", 12, 2000)]
        for budget, style, expected in [(2000, "efficient", "taxi"), (2000, "budget", "subway"),
                                        (1000, "efficient", "subway"), (1000, "budget", "subway")]:
            with self.subTest(budget=budget, style=style):
                result = plan_day(DayRequest(0, 60, budget), "start", places,
                                  {("start", "A"): options}, {"other": 5}, style=style)
                self.assertEqual(result.schedule.legs[0].travel.mode, expected)

    def test_same_finish_time_keeps_low_walking_and_low_cost_alternatives(self):
        first = Place("A", 10, 0)
        second = Place("B", 10, 1000)
        travel = {
            ("start", "A"): [TravelOption("walk", 20), TravelOption("taxi", 20, 1000)],
            ("A", "B"): [TravelOption("walk", 5)],
        }
        for budget, expected in [(2000, "taxi"), (1000, "walk")]:
            day = DayRequest(0, 60, budget, must_visit="A", reservation=Visit(second, 45))
            result = plan_day(day, "start", {"A": first, "B": second}, travel, {}, style="relaxed")
            self.assertEqual(result.schedule.legs[0].travel.mode, expected)

    def test_invalid_preferences(self):
        day = DayRequest(0, 60, 0)
        with self.assertRaises(ValueError):
            plan_day(day, "start", {}, {}, {"art": 6})
        with self.assertRaises(ValueError):
            plan_day(day, "start", {}, {}, {}, style="unknown")


class MidtownTests(unittest.TestCase):
    def test_weekday_closures_and_late_hours(self):
        _, monday, _ = load_midtown(date(2027, 1, 11))
        _, friday, _ = load_midtown(date(2027, 1, 15))
        self.assertNotIn("morgan", monday)
        self.assertIn("morgan", friday)
        self.assertEqual(monday["moma"].closes_minute, 17 * 60 + 30)
        self.assertEqual(friday["moma"].closes_minute, 20 * 60 + 30)

    def test_all_styles_keep_the_booking_and_budget(self):
        origin, places, travel = load_midtown(date(2027, 1, 14))
        day = DayRequest(540, 1080, 6000, must_visit="bryant", reservation=Visit(places["moma"], 900))
        ratings = {p.category: 4 for p in places.values()}
        for style in STYLES:
            with self.subTest(style=style):
                plan = plan_day(day, origin, places, travel, ratings, style=style)
                self.assertIsInstance(plan, Plan)
                self.assertIn("bryant", route(plan))
                self.assertIn(day.reservation, [leg.visit for leg in plan.schedule.legs])
                self.assertEqual(len(route(plan)), len(set(route(plan))))
                self.assertLessEqual(plan.schedule.total_cents, day.budget_cents)
                self.assertLessEqual(plan.schedule.finish_minute(day), day.end_minute)
