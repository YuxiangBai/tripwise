import unittest

from tests.test_trip import build
from tripwise.feasibility import Conflict
from tripwise.trip import Commitments, preview_regeneration, preview_trip_delay


class RegenerationTests(unittest.TestCase):
    def test_change_only_the_middle_day(self):
        original = build(Commitments("bryant"), Commitments(), Commitments(reservation=("moma", 900)))
        trip, _ = preview_trip_delay(original, 0, completed=1, delay_minutes=45, spent_cents=750)
        updated, change = preview_regeneration(trip, 1, skip=frozenset({"morgan"}))
        self.assertEqual(change.original, trip.days[1].schedule)
        self.assertEqual(change.updated, updated.days[1].schedule)
        self.assertEqual(updated.days[0], trip.days[0])
        self.assertEqual(updated.days[2], trip.days[2])
        self.assertIn("morgan", trip.days[1].scheduled)
        self.assertNotIn("morgan", updated.days[1].scheduled)
        self.assertEqual(trip.total_cents, 10550)
        self.assertEqual(updated.total_cents, 8050)
        self.assertEqual(updated.spent_cents, 750)
        self.assertLessEqual(updated.total_cents, trip.budget_cents)

    def test_automatic_alternative_even_when_every_place_is_used(self):
        trip = build(Commitments("bryant"), Commitments(), Commitments(reservation=("moma", 900)))
        updated, change = preview_regeneration(trip, 1)
        self.assertNotEqual(change.original, change.updated)
        self.assertEqual(updated.days[1].scheduled, trip.days[1].scheduled)
        self.assertTrue(change.changes)
        self.assertEqual(len(set().union(*(d.scheduled for d in updated.days))), 9)

    def test_midday_regeneration_uses_last_location_time_and_actual_spending(self):
        original = build(Commitments("bryant", ("moma", 900)))
        trip, _ = preview_trip_delay(original, 0, completed=2, delay_minutes=45, spent_cents=750)
        updated, _ = preview_regeneration(trip, 0, skip=frozenset({"morgan"}))
        day = updated.days[0]
        self.assertEqual(day.completed, 2)
        self.assertEqual(day.schedule.legs[:2], trip.days[0].schedule.legs[:2])
        self.assertEqual(day.resume_minute, 662)
        future = day.schedule.legs[2:]
        self.assertEqual(future[0].arrival_minute, 662 + future[0].travel.minutes)
        self.assertIn(day.request.reservation, [leg.visit for leg in future])
        self.assertIn("bryant", day.scheduled)
        self.assertNotIn("morgan", day.scheduled)
        self.assertTrue(day.scheduled - trip.days[0].scheduled)
        pending = sum(l.travel.fare_cents + l.visit.place.admission_cents for l in future)
        self.assertEqual(updated.total_cents, pending + 750)
        delayed, _ = preview_trip_delay(updated, 0, completed=2, delay_minutes=5)
        self.assertEqual(delayed.days[0].resume_minute, 667)
        self.assertNotIn("morgan", delayed.days[0].scheduled)
        self.assertEqual(delayed.spent_cents, 750)

    def test_skip_validation_and_protected_visits(self):
        trip = build(Commitments("bryant", ("moma", 900)), Commitments())
        trip, _ = preview_trip_delay(trip, 0, completed=1, delay_minutes=0)
        completed = trip.days[0].schedule.legs[0].visit.place.key
        for key in ("bryant", "moma", completed, "invalid", *trip.days[1].scheduled):
            with self.subTest(key=key), self.assertRaises(ValueError):
                preview_regeneration(trip, 0, skip=frozenset({key}))
        for index in (-1, 2):
            with self.assertRaises(ValueError):
                preview_regeneration(trip, index)

    def test_no_alternative_and_completed_day(self):
        trip = build(Commitments("bryant"), ratings={"nature": 5})
        self.assertIsInstance(preview_regeneration(trip, 0), Conflict)
        finished, _ = preview_trip_delay(trip, 0, completed=1, delay_minutes=0)
        self.assertEqual(preview_regeneration(finished, 0).place_name, "Day complete")

    def test_skipping_and_restoring_without_charging_old_visits(self):
        trip = build(Commitments(), ratings={"museums": 5}, budget_cents=3000)
        for _ in range(3):
            updated, _ = preview_regeneration(trip, 0)
            self.assertNotEqual(updated.days[0].scheduled, trip.days[0].scheduled)
            self.assertLessEqual(updated.total_cents, 3000)
            trip = updated
        trip = build(Commitments(), ratings={"food": 5})
        empty, _ = preview_regeneration(trip, 0, skip=frozenset({"market"}))
        self.assertFalse(empty.days[0].scheduled)
        restored, _ = preview_regeneration(empty, 0, skip=frozenset())
        self.assertEqual(restored.days[0].scheduled, {"market"})
