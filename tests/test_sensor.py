import unittest

from custom_components.techem.sensor import unique_id_suffix


class UniqueIdTest(unittest.TestCase):
    def test_sensors_from_before_2_0_keep_their_unique_ids(self):
        self.assertEqual(unique_id_suffix("hca", "month_total"), "heat_total")
        self.assertEqual(
            unique_id_suffix("hca", "month_change_property_average"), "comparison_property"
        )
        self.assertEqual(unique_id_suffix("hca", "room_kitchen"), "room_kitchen")
        self.assertEqual(unique_id_suffix("hca", "meter_123"), "meter_123")

    def test_new_sensors_are_prefixed_with_their_quantity(self):
        self.assertEqual(unique_id_suffix("hca", "year_total"), "hca_year_total")


if __name__ == "__main__":
    unittest.main()
