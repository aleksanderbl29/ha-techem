from datetime import date
import unittest

from custom_components.techem.coordinator import Period, ReportPeriods
from custom_components.techem.models import Tenancy


def tenancy(data_from, data_to):
    return Tenancy(1, "Home", date.fromisoformat(data_from), date.fromisoformat(data_to))


class ReportPeriodsTest(unittest.TestCase):
    def test_periods_end_yesterday(self):
        periods = ReportPeriods.ending_before(
            date(2026, 12, 12), tenancy("2020-01-01", "2026-12-12")
        )
        self.assertEqual(periods.year, Period(date(2026, 1, 1), date(2026, 12, 11)))
        self.assertEqual(periods.week, Period(date(2026, 12, 5), date(2026, 12, 11)))
        self.assertEqual(periods.month, Period(date(2026, 11, 12), date(2026, 12, 11)))
        self.assertEqual(periods.week.days, 7)
        self.assertEqual(periods.day, Period(date(2026, 12, 11), date(2026, 12, 11)))

    def test_periods_end_with_the_latest_data(self):
        periods = ReportPeriods.ending_before(
            date(2026, 12, 12), tenancy("2020-01-01", "2026-12-01")
        )
        self.assertEqual(periods.week, Period(date(2026, 11, 25), date(2026, 12, 1)))

    def test_periods_start_with_the_first_data(self):
        periods = ReportPeriods.ending_before(
            date(2026, 12, 12), tenancy("2026-12-09", "2026-12-12")
        )
        self.assertEqual(periods.week, Period(date(2026, 12, 9), date(2026, 12, 11)))
        self.assertEqual(periods.week.days, 3)

    def test_no_periods_before_the_first_data(self):
        periods = ReportPeriods.ending_before(
            date(2026, 12, 12), tenancy("2026-12-12", "2026-12-12")
        )
        self.assertEqual(periods, ReportPeriods(None, None, None, None))

    def test_new_year_reports_the_completed_year(self):
        periods = ReportPeriods.ending_before(date(2027, 1, 1), tenancy("2020-01-01", "2027-01-01"))
        self.assertEqual(periods.year, Period(date(2026, 1, 1), date(2026, 12, 31)))


if __name__ == "__main__":
    unittest.main()
