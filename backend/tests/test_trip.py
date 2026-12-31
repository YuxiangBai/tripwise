import unittest
from datetime import date, timedelta
from itertools import permutations

from tripwise.catalog import load_midtown
from tripwise.feasibility import Conflict
from tripwise.local_search import optimize_day
from tripwise.models import Place, TravelOption
from tripwise.trip import Commitments, plan_trip, preview_trip_delay


START = date(2027, 1, 14)
RATINGS = dict(museums=5, nature=4, history=4, architecture=3, landmarks=3,
               food=3, entertainment=2, shopping=1)


def build(*days, **kwargs):
    options = dict(start_minute=540, end_minute=1080, budget_cents=12000, ratings=RATINGS)
    return plan_trip(START, days, **(options | kwargs))


class TripTests(unittest.TestCase):
    def test_one_day_matches_existing_optimizer(self):
        trip = build(Commitments("bryant", ("moma", 900)))
        day = trip.days[0]
        expected = optimize_day(day.request, *load_midtown(START), RATINGS)
        self.assertEqual(expected.schedule, day.schedule)
        self.assertEqual(day.request.budget_cents, 12000)

    def test_three_day_budget_and_closure(self):
        def load(on):
            # Day 2 has only a repeat and a future booking. The gallery opens Day 3.
            places = {"tour": Place("tour", 30, 14000), "show": Place("show", 45, 5000)}
            if on == START + timedelta(days=2):
                places["gallery"] = Place("gallery", 30, 25000)
            travel = {(a, b): [TravelOption("taxi", 10, 1000 if b == "show" else 0)]
                      for a, b in permutations(["start", *places], 2)}
            return "start", places, travel

        trip = build(Commitments("tour"), Commitments(), Commitments(reservation=("show", 900)),
                     load=load, ratings={"other": 5}, budget_cents=45000, style="explorer")
        first, second, third = trip.days
        self.assertEqual(first.schedule.total_cents, 14000)
        self.assertEqual(third.reserved_cents, 6000)
        self.assertEqual(second.request.budget_cents, 12500)
        self.assertFalse(second.schedule.legs)
        self.assertEqual(third.request.budget_cents, 31000)
        self.assertEqual(third.scheduled, {"show", "gallery"})
        self.assertEqual(trip.total_cents, 45000)

    def test_five_days_no_duplicates_and_future_must_visit(self):
        trip = build(*([Commitments()] * 4), Commitments("bryant"), budget_cents=12001)
        used = set()
        for i, day in enumerate(trip.days):
            self.assertEqual(day.on, START + timedelta(days=i))
            self.assertFalse(used & day.scheduled)
            self.assertTrue(day.scheduled <= load_midtown(day.on)[1].keys())
            self.assertLessEqual(day.schedule.total_cents, day.request.budget_cents)
            used.update(day.scheduled)
        self.assertIn("bryant", trip.days[-1].scheduled)
        self.assertLessEqual(trip.total_cents, 12001)

    def test_flexible_stars_use_open_dates_and_report_infeasible_visits(self):
        def load(on):
            places = {"garden": Place("Garden", 50, 0, place_id="garden")}
            if on != START:
                places["museum"] = Place("Museum", 50, 0, place_id="museum")
            return "hotel", places, {(a, b): [TravelOption("walk", 5)]
                                    for a, b in permutations(["hotel", *places], 2)}
        params = dict(load=load, ratings={}, end_minute=600, flexible_must=("museum", "garden"))
        trip = build(Commitments(), Commitments(), **params)
        self.assertEqual([d.scheduled for d in trip.days], [{"garden"}, {"museum"}])
        conflict = build(Commitments(), Commitments(), **(params | {"end_minute": 580}))
        self.assertIsInstance(conflict, Conflict)
        self.assertIn("Museum", conflict.reasons[0])

    def test_dinner_ending_after_day_reports_reservation_hours(self):
        dinner = Place("Steakhouse", 90, 0, place_id="dinner")
        def load(on):
            return "hotel", {"dinner": dinner}, {("hotel", "dinner"): [TravelOption("subway", 20)]}
        commitments = Commitments(reservation=("dinner", 1080))
        conflict = build(commitments, load=load)
        self.assertIn("18:00–19:30", conflict.reasons[0])
        self.assertIn("09:00–18:00", conflict.reasons[0])
        trip = build(commitments, load=load, end_minute=1170)
        self.assertEqual(trip.days[0].schedule.legs[-1].visit.end_minute, 1170)

    def test_required_stop_conflicts(self):
        cases = [
            (build(Commitments("bryant"), Commitments(reservation=("bryant", 600))), "another day"),
            (build(*([Commitments()] * 4), Commitments("morgan")), "closed"),
            (build(Commitments("moma"), Commitments("mad"), budget_cents=4999), "$50.00"),
            (build(Commitments(), Commitments(reservation=("mad", 540))), "opening"),
        ]
        for problem, message in cases:
            self.assertIsInstance(problem, Conflict)
            self.assertIn(message, problem.reasons[0])

    def test_spending_and_preview_do_not_charge_a_day_twice(self):
        trip = build(Commitments(), Commitments(), Commitments(reservation=("moma", 900)))
        second, _ = preview_trip_delay(trip, 0, completed=1, delay_minutes=15, spent_cents=500)
        revised, _ = preview_trip_delay(second, 1, completed=1, delay_minutes=5, spent_cents=700)
        self.assertEqual(trip.spent_cents, 0)
        self.assertEqual(revised.spent_cents, 1200)
        self.assertEqual(revised.days[2], trip.days[2])
        pending = sum(l.travel.fare_cents + l.visit.place.admission_cents
                      for d in revised.days for l in d.schedule.legs[d.completed:])
        self.assertEqual(revised.total_cents, 1200 + pending)
        self.assertLessEqual(revised.total_cents, revised.budget_cents)
        self.assertFalse(revised.days[0].scheduled & revised.days[1].scheduled)
        too_much = preview_trip_delay(revised, 0, completed=1, delay_minutes=0, spent_cents=12000)
        self.assertIsInstance(too_much, Conflict)

    def test_trip_length(self):
        for count in [0, 6]:
            with self.assertRaises(ValueError):
                build(*([Commitments()] * count))

    def test_calendar_rollover_and_odd_cent_carry(self):
        trip = plan_trip(date(2027, 12, 31), [Commitments(), Commitments()],
                         start_minute=540, end_minute=1080, budget_cents=1001,
                         ratings={"nature": 5})
        first, second = trip.days
        self.assertEqual(first.request.budget_cents, 500)
        self.assertEqual(first.scheduled, {"bryant"})
        self.assertEqual(second.on, date(2028, 1, 1))
        self.assertEqual(second.request.budget_cents, 1001)
        self.assertFalse(second.scheduled)

    def test_three_day_browser_example(self):
        trip = build(Commitments("bryant"), Commitments(), Commitments(reservation=("moma", 900)))
        self.assertEqual(sum(len(d.scheduled) for d in trip.days), 9)
        self.assertEqual(len(set().union(*(d.scheduled for d in trip.days))), 9)
        self.assertEqual(trip.total_cents, 9800)
        changed, _ = preview_trip_delay(trip, 0, completed=1, delay_minutes=45, spent_cents=750)
        self.assertEqual(changed.total_cents, 10550)
        self.assertEqual(changed.days[1:], trip.days[1:])
        self.assertIn(trip.days[2].request.reservation, [leg.visit for leg in changed.days[2].schedule.legs])
