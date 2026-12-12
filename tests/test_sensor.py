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
        self.assertEqual(unique_id_suffix("heat-energy", "year_total"), "energy_yearly")
        self.assertEqual(
            unique_id_suffix("total-water-volume", "week_daily_average"), "water_daily_average"
        )

    def test_new_sensors_are_prefixed_with_their_quantity(self):
        self.assertEqual(unique_id_suffix("hca", "year_total"), "hca_year_total")
        self.assertEqual(
            unique_id_suffix("hot-water-volume", "room_bath"), "hot-water-volume_room_bath"
        )


if __name__ == "__main__":
    unittest.main()
