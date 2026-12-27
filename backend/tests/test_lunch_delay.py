import unittest

from examples.lunch_delay import arrival_minute


class LunchDelayTests(unittest.TestCase):
    def test_original_route_arrives_at_1420(self):
        self.assertEqual(arrival_minute(0, include_gallery=True), 14 * 60 + 20)

    def test_last_on_time_arrival(self):
        self.assertEqual(arrival_minute(40, include_gallery=True), 15 * 60)
        self.assertEqual(arrival_minute(41, include_gallery=True), 15 * 60 + 1)

    def test_delayed_route_misses_reservation_by_five_minutes(self):
        self.assertEqual(arrival_minute(45, include_gallery=True), 15 * 60 + 5)

    def test_direct_walk_after_delay_arrives_at_1355(self):
        self.assertEqual(arrival_minute(45, include_gallery=False), 13 * 60 + 55)
