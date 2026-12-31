import unittest
from datetime import date

from tripwise.subway import NETWORK, nearby, service_ids, subway_option


class SubwayTests(unittest.TestCase):
    def ride(self, a, b, on=date(2027, 1, 5)):
        def endpoint(station):
            _, lat, lon, zone = NETWORK["stations"][station]
            return (lat, lon), zone
        return subway_option(*endpoint(a), *endpoint(b), service_ids(on))

    def test_l_train_direct_in_both_directions(self):
        for start, end in [("L08", "L17"), ("L17", "L08")]:
            ride = self.ride(start, end)
            self.assertIn("L train", ride.via)
            self.assertNotIn("transfer", ride.via)
            self.assertLess(ride.minutes, 30)

    def test_queens_to_lexington_avenue_with_transfer(self):
        ride = self.ride("721", "629")
        self.assertIn("7 train", ride.via)
        self.assertIn("Grand Central-42 St · transfer to", ride.via)
        self.assertGreaterEqual(ride.walking_minutes, 3)
        self.assertEqual(ride.fare_cents, 300)

    def test_service_calendar_and_holiday_exception(self):
        self.assertEqual(service_ids(date(2027, 1, 1)), ("Sunday",))
        self.assertEqual(service_ids(date(2027, 1, 2)), ("Saturday",))
        self.assertEqual(service_ids(date(2027, 1, 5)), ("Weekday",))
        self.assertEqual(service_ids(date(2028, 1, 2)), ("Sunday",))

    def test_island_routing_respects_water(self):
        self.assertIn("Staten Island Railway", self.ride("S31", "S09").via)
        self.assertFalse(nearby((40.8473, -73.7866), "City Island"))
        self.assertIsNone(self.ride("S31", "L08"))
