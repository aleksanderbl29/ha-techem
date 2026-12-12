import asyncio
from datetime import date
import unittest

from custom_components.techem.api import (
    TechemApi,
    TechemAuth,
    TechemAuthError,
    Tokens,
)
from custom_components.techem.models import ConsumptionQuery, ConsumptionReport

SERIES = [
    {"quantity": "hca", "measurement_unit": "hca-unit", "expressed_as": None},
    {"quantity": "hca", "measurement_unit": "gram-co2", "expressed_as": "co2"},
]


def row(value, *, room=None, meter=None, comparisons=()):
    return {
        "summary": [value, None],
        "room_name": room,
        "meter_id": meter,
        "comparisons": [{"summary": [v, None], "change_ratio": [r, None]} for v, r in comparisons],
    }


class ConsumptionQueryTest(unittest.TestCase):
    def test_grouped_query_requests_total_and_repeats_comparisons(self):
        query = ConsumptionQuery(
            7,
            "hca",
            date(2026, 1, 1),
            date(2026, 1, 7),
            "room",
            ("previous-period", "previous-year"),
        )
        self.assertEqual(
            query.to_params(),
            [
                ("tenancy", "7"),
                ("quantity", "hca"),
                ("from_date", "2026-01-01"),
                ("to_date", "2026-01-07"),
                ("group_by", "room"),
                ("total", "true"),
                ("comparison", "previous-period"),
                ("comparison", "previous-year"),
            ],
        )

    def test_ungrouped_query_omits_grouping(self):
        params = dict(ConsumptionQuery(7, "hca", date(2026, 1, 1), date(2026, 1, 7)).to_params())
        self.assertNotIn("group_by", params)
        self.assertNotIn("total", params)


class ConsumptionReportTest(unittest.TestCase):
    def test_rooms_with_total_and_comparisons(self):
        report = ConsumptionReport.from_api(
            {
                "series": SERIES,
                "comparisons": [
                    {"comparison": "previous-period"},
                    {"comparison": "property-average"},
                ],
                "rows": [row(10.0, room="Kitchen", comparisons=[(20.0, -0.5), (None, None)])],
                "total": row(25.0, comparisons=[(50.0, -0.5), (20.0, 0.25)]),
            },
            "hca",
        )
        self.assertEqual(report.total.value, 25.0)
        self.assertEqual(report.total.unit, "hca-unit")
        self.assertEqual(report.total.change_percent("property-average"), 25.0)
        self.assertEqual(report.rooms["Kitchen"].change_percent("previous-period"), -50.0)
        self.assertIsNone(report.rooms["Kitchen"].change_percent("property-average"))
        self.assertIsNone(report.total.change_percent("previous-year"))

    def test_single_ungrouped_row_is_the_total(self):
        report = ConsumptionReport.from_api(
            {"series": SERIES, "comparisons": [], "rows": [row(5.0)], "total": None}, "hca"
        )
        self.assertEqual(report.total.value, 5.0)
        self.assertEqual(report.rooms, {})

    def test_meter_rows(self):
        report = ConsumptionReport.from_api(
            {
                "series": SERIES,
                "comparisons": [],
                "rows": [row(1.0, meter=3), row(2.0, meter=4)],
                "total": None,
            },
            "hca",
        )
        self.assertIsNone(report.total)
        self.assertEqual({k: v.value for k, v in report.meters.items()}, {3: 1.0, 4: 2.0})

    def test_missing_series_is_rejected(self):
        with self.assertRaises(ValueError):
            ConsumptionReport.from_api({"series": SERIES, "rows": []}, "total-water-volume")


def tokens(name, valid=True):
    return Tokens(f"access-{name}", float("inf") if valid else 0.0, f"refresh-{name}")


class FakeClient:
    base_url = "https://example.invalid/api/v2/"

    def __init__(self, *, refresh_ok=True, sign_in_ok=True):
        self.refresh_ok, self.sign_in_ok = refresh_ok, sign_in_ok
        self.calls = []
        self.responses = {}

    async def refresh(self, refresh_token):
        self.calls.append(("refresh", refresh_token))
        await asyncio.sleep(0)
        if not self.refresh_ok:
            raise TechemAuthError(401, "refresh-token-reused")
        return tokens(f"from-{refresh_token}")

    async def sign_in(self, email, password):
        self.calls.append(("sign_in", email))
        if not self.sign_in_ok:
            raise TechemAuthError(401, "invalid-credentials")
        return tokens("signed-in")

    async def request(self, method, path, *, token=None, params=None, json=None):
        self.calls.append(("get", path, token))
        response = self.responses[path]
        if isinstance(response, list):
            response = response.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class TechemAuthTest(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_callers_share_one_refresh_and_persist_rotation(self):
        client, saved = FakeClient(), []
        auth = TechemAuth(client, refresh_token="old", on_refresh_token=saved.append)
        results = await asyncio.gather(*(auth.access_token() for _ in range(5)))
        self.assertEqual(set(results), {"access-from-old"})
        self.assertEqual(client.calls, [("refresh", "old")])
        self.assertEqual(saved, ["refresh-from-old"])

    async def test_renewal_uses_the_rotated_refresh_token(self):
        client = FakeClient()
        auth = TechemAuth(client, tokens=tokens("first", valid=False))
        await auth.access_token()
        self.assertEqual(client.calls, [("refresh", "refresh-first")])

    async def test_falls_back_to_password_when_refresh_is_rejected(self):
        client = FakeClient(refresh_ok=False)
        auth = TechemAuth(client, refresh_token="old", credentials=("a@b.c", "pw"))
        self.assertEqual(await auth.access_token(), "access-signed-in")
        self.assertEqual(client.calls, [("refresh", "old"), ("sign_in", "a@b.c")])

    async def test_without_password_a_rejected_refresh_is_an_auth_error(self):
        auth = TechemAuth(FakeClient(refresh_ok=False), refresh_token="old")
        with self.assertRaises(TechemAuthError):
            await auth.access_token()


class TechemApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_retries_once_with_a_new_token_after_401(self):
        client = FakeClient()
        client.responses["tenancies"] = [
            TechemAuthError(401, "invalid-token"),
            {
                "results": [
                    {
                        "tenancy_id": 1,
                        "address": "Home",
                        "data_from": "2026-01-01",
                        "data_to": "2026-02-01",
                    }
                ],
                "next": None,
            },
        ]
        api = TechemApi(client, TechemAuth(client, tokens=tokens("stale")))
        [tenancy] = await api.tenancies()
        self.assertEqual((tenancy.id, tenancy.address), (1, "Home"))
        self.assertEqual(
            client.calls,
            [
                ("get", "tenancies", "access-stale"),
                ("refresh", "refresh-stale"),
                ("get", "tenancies", "access-from-refresh-stale"),
            ],
        )

    async def test_follows_pagination_within_the_api(self):
        client = FakeClient()
        meter = {"meter_id": 1, "meter_number": "11", "room_name": "Bath", "quantities": ["hca"]}
        client.responses["meters"] = {"results": [meter], "next": client.base_url + "meters?page=2"}
        client.responses["meters?page=2"] = {"results": [{**meter, "meter_id": 2}], "next": None}
        api = TechemApi(client, TechemAuth(client, tokens=tokens("t")))
        self.assertEqual([m.id for m in await api.meters(9)], [1, 2])


if __name__ == "__main__":
    unittest.main()
