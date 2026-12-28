import unittest
from dataclasses import replace
from itertools import permutations

from examples.replan import lunch_demo
from tripwise.feasibility import Conflict, Schedule, evaluate_route
from tripwise.models import DayRequest, Place, TravelOption, Visit
from tripwise.replan import Preview, replan_after_delay


class LunchDelayTests(unittest.TestCase):
    def test_zero_delay_returns_the_saved_plan(self):
        result = lunch_demo(0)
        self.assertIs(result.original, result.updated)
        self.assertEqual(result.changes, ())

    def test_last_possible_arrival_replays_without_removing_the_gallery(self):
        result = lunch_demo(40)
        self.assertEqual(result.method, "replay")
        self.assertEqual(len(result.updated.legs), 3)
        self.assertEqual(result.updated.legs[-1].wait_minutes, 0)
        self.assertEqual(result.updated.legs[1].visit.start_minute, 13 * 60 + 50)

    def test_delay_preserves_lunch_and_booking_and_explains_conflict(self):
        result = lunch_demo(45)
        self.assertEqual(result.method, "repair")
        self.assertEqual(result.resume_minute, 13 * 60 + 45)
        self.assertIn("by 5 min", result.original_conflict.reasons[0])
        self.assertEqual(len(result.original.legs), 3)
        self.assertIs(result.updated.legs[0], result.original.legs[0])
        self.assertEqual(result.updated.legs[-1].visit, result.original.legs[-1].visit)
        self.assertEqual(result.updated.legs[-1].wait_minutes, 65)
        self.assertEqual(result.updated.total_cents, 4000)
        removed = [c.before.visit.place.name for c in result.changes if c.after is None]
        self.assertEqual(removed, ["Gallery"])

    def test_short_alternative_is_inserted(self):
        result = lunch_demo(45, short_stop=True)
        added = [c.after.visit.place.name for c in result.changes if c.before is None]
        self.assertEqual(added, ["Sculpture garden"])
        self.assertEqual(result.updated.legs[1].visit.start_minute, 13 * 60 + 55)

    def test_mandatory_gallery_cannot_be_silently_dropped(self):
        result = lunch_demo(45, mandatory=True)
        self.assertIsInstance(result, Conflict)
        self.assertIn("by 5 min", " ".join(result.reasons))

    def test_missed_booking_reports_a_conflict_even_after_removing_gallery(self):
        result = lunch_demo(111)
        self.assertIsInstance(result, Conflict)
        self.assertIn("by 1 min", result.reasons[0])


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.places = {key: Place(key, 20, 100, category=key) for key in "ABC"}
        self.travel = {pair: [TravelOption("taxi", 5, 50)]
                       for pair in permutations(["Hotel", *self.places], 2)}
        self.day = DayRequest(0, 75, 450, must_visit="A", reservation=Visit(self.places["A"], 5))
        self.original = evaluate_route(self.day, "Hotel", list(self.places.values()), self.travel)
        self.assertIsInstance(self.original, Schedule)

    def replan(self, completed=1, delay=1, **kwargs):
        return replan_after_delay(self.day, "Hotel", self.places, self.travel,
                                  {"A": 5, "B": 2, "C": 4}, self.original,
                                  completed=completed, delay_minutes=delay, **kwargs)

    def test_completed_commitment_is_never_rebooked(self):
        result = self.replan()
        self.assertEqual([leg.visit.place.key for leg in result.updated.legs], ["A", "C"])
        self.assertEqual(result.spent_cents, 150)
        self.assertEqual(result.updated.total_cents, 300)
        self.assertEqual(result.updated.legs[-1].arrival_minute, 31)

    def test_corrected_spending_is_carried_over_once(self):
        result = self.replan(delay=0, spent_cents=290)
        self.assertEqual(result.updated.total_cents, 440)
        self.original = result.updated
        again = self.replan()
        self.assertEqual(again.spent_cents, 290)
        self.assertEqual(again.updated.total_cents, 440)
        self.assertIsInstance(self.replan(spent_cents=451), Conflict)

    def test_delay_before_the_first_stop_and_at_the_end(self):
        self.assertIsInstance(self.replan(completed=0), Conflict)
        done = self.replan(completed=3, delay=0)
        self.assertEqual(done.updated, self.original)
        self.assertIsInstance(self.replan(completed=3, delay=1), Conflict)

    def test_bad_progress_input(self):
        for count, delay in [(-1, 0), (4, 0), (0, -1)]:
            with self.assertRaises(ValueError):
                self.replan(completed=count, delay=delay)
        with self.assertRaises(ValueError):
            self.replan(spent_cents=-1)

    def test_score_tie_preserves_an_original_stop(self):
        day = DayRequest(0, 50, 300)
        original = evaluate_route(day, "Hotel", [self.places["B"], self.places["C"]], self.travel)
        result = replan_after_delay(day, "Hotel", self.places, self.travel,
                                    {"A": 4, "B": 4, "C": 4}, original,
                                    completed=0, delay_minutes=5, style=None)
        self.assertIsInstance(result, Preview)
        self.assertEqual(result.method, "repair")
        self.assertIn(result.updated.legs[0].visit.place.key, {"B", "C"})

    def test_rebuild_can_outscore_a_repair_by_reordering(self):
        # Only B → A saves the five minutes needed to keep all three visits.
        places = dict(self.places, C=replace(self.places["C"], duration_minutes=10))
        travel = self.travel.copy()
        travel["B", "A"] = [TravelOption("walk", 0)]
        day = DayRequest(0, 65, 450)
        original = evaluate_route(day, "Hotel", list(places.values()), travel)
        result = replan_after_delay(day, "Hotel", places, travel,
                                    {"A": 5, "B": 5, "C": 1}, original,
                                    completed=0, delay_minutes=5, style=None)
        self.assertEqual(result.method, "rebuild")
        self.assertEqual(len(result.updated.legs), 3)
        self.assertEqual(result.updated.finish_minute(day), 65)
