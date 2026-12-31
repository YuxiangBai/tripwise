import unittest

from tripwise.subway_timetable import earliest, runs


class TimetableTests(unittest.TestCase):
    def test_station_walk_and_transfer_minimum_decide_which_trains_are_catchable(self):
        # Seconds from midnight. Arrive at B at 150; a 30-second transfer misses the 179 train.
        trains = [("1", ["A", "B"], [0, 50], [0, 50], [100, 200]),
                  ("2", ["B", "C"], [0, 40], [0, 40], [179, 180, 280])]
        def ride(start):
            return earliest(trains, [("A", 10)], [("C", 15)], start, {"B": [("B", 30)]})
        early = ride(90)
        self.assertEqual(early[:2], (235, 55))
        self.assertEqual([leg[2] for leg in early[2]], [100, 180])
        self.assertEqual(ride(91)[0], 335)
        self.assertIsNone(ride(191))

    def test_previous_service_day_keeps_trains_that_cross_midnight(self):
        previous = runs(("Weekday",), True)
        self.assertTrue(previous)
        self.assertTrue(all(start + arrivals[-1] >= 0 for _, _, arrivals, _, starts in previous for start in starts))
