"""Coordinator fetching a Techem tenancy's consumption reports."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TechemApi, TechemAuth, TechemAuthError, TechemClient, TechemError
from .const import (
    CONF_COUNTRY,
    CONF_OBJECT_ID,
    CONF_REFRESH_TOKEN,
    CONF_TENANCY_ID,
    DOMAIN,
    UPDATE_INTERVAL,
)
from .models import (
    COMPARISON_PREVIOUS_PERIOD,
    COMPARISON_PREVIOUS_YEAR,
    COMPARISON_PROPERTY_AVERAGE,
    ConsumptionQuery,
    ConsumptionReport,
    Meter,
    Period,
    Reading,
    Tenancy,
)
from .quantities import CLIMATE_QUANTITIES, CONSUMPTION_QUANTITIES
from .statistics import async_import_daily_statistics

_LOGGER = logging.getLogger(__name__)

type TechemConfigEntry = ConfigEntry[TechemCoordinator]


@dataclass(frozen=True)
class ReportPeriods:
    """The periods reported on, each clipped to the days Techem has data for."""

    day: Period | None
    year: Period | None
    week: Period | None
    month: Period | None

    @classmethod
    def ending_before(cls, today: date, tenancy: Tenancy) -> ReportPeriods:
        """Periods up to yesterday, the last complete day."""
        end = min(today - timedelta(days=1), tenancy.data_to)

        def since(start: date) -> Period | None:
            start = max(start, tenancy.data_from)
            return Period(start, end) if start <= end else None

        return cls(
            day=since(end),
            year=since(date(end.year, 1, 1)),
            week=since(end - timedelta(days=6)),
            month=since(end - timedelta(days=29)),
        )


@dataclass(frozen=True)
class QuantityData:
    """Readings of one quantity."""

    year: Reading | None
    week: Reading | None
    week_days: int
    month: ConsumptionReport | None
    month_by_meter: ConsumptionReport | None


@dataclass(frozen=True)
class TechemData:
    """Everything the sensors show for one tenancy."""

    tenancy: Tenancy
    meters: Mapping[int, Meter]
    quantities: Mapping[str, QuantityData]
    # Yesterday's room averages of indoor climate quantities.
    climate: Mapping[str, ConsumptionReport] = field(default_factory=dict)


class TechemCoordinator(DataUpdateCoordinator[TechemData]):
    """Polls the Techem resident API for one tenancy."""

    config_entry: TechemConfigEntry

    def __init__(self, hass: HomeAssistant, entry: TechemConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._statistics_task: asyncio.Task[None] | None = None
        client = TechemClient(async_get_clientsession(hass), entry.data[CONF_COUNTRY])
        password = entry.data.get(CONF_PASSWORD)
        self.api = TechemApi(
            client,
            TechemAuth(
                client,
                refresh_token=entry.data.get(CONF_REFRESH_TOKEN),
                credentials=(entry.data[CONF_EMAIL], password) if password else None,
                on_refresh_token=self._save_refresh_token,
            ),
        )

    @property
    def home_id(self) -> str:
        """Identify the tenancy in unique IDs; migrated entries keep their object ID."""
        data = self.config_entry.data
        return data.get(CONF_OBJECT_ID) or str(data[CONF_TENANCY_ID])

    @callback
    def _save_refresh_token(self, refresh_token: str) -> None:
        self._update_entry_data({CONF_REFRESH_TOKEN: refresh_token})

    @callback
    def _update_entry_data(self, changes: Mapping, **kwargs) -> None:
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, **changes}, **kwargs
        )

    async def _async_setup(self) -> None:
        if CONF_TENANCY_ID not in self.config_entry.data:
            await _translate_errors(self._adopt_only_tenancy())

    async def _async_update_data(self) -> TechemData:
        data = await _translate_errors(self._fetch())
        self._schedule_statistics_import(data)
        return data

    @callback
    def _schedule_statistics_import(self, data: TechemData) -> None:
        """Import new daily readings in the background, one import at a time."""
        if "recorder" not in self.hass.config.components or (
            self._statistics_task and not self._statistics_task.done()
        ):
            return
        self._statistics_task = self.config_entry.async_create_background_task(
            self.hass, self._import_statistics(data), "techem_statistics_import"
        )

    async def _import_statistics(self, data: TechemData) -> None:
        yesterday = dt_util.now().date() - timedelta(days=1)
        for quantity in data.quantities:
            try:
                await async_import_daily_statistics(
                    self.hass, self.api, data.tenancy, self.home_id, quantity, yesterday
                )
            except TechemError as err:
                _LOGGER.warning("Could not import the Techem %s history: %s", quantity, err)

    async def _adopt_only_tenancy(self) -> None:
        """Resolve the tenancy of an entry migrated from the GraphQL API."""
        tenancies = await self.api.tenancies()
        if len(tenancies) != 1:
            raise ConfigEntryAuthFailed("Sign in again to choose a Techem home")
        unique_id = str(tenancies[0].id)
        if any(
            entry.unique_id == unique_id
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if entry.entry_id != self.config_entry.entry_id
        ):
            raise ConfigEntryError("This Techem home is already configured")
        self._update_entry_data({CONF_TENANCY_ID: tenancies[0].id}, unique_id=unique_id)

    async def _fetch(self) -> TechemData:
        tenancy_id = self.config_entry.data[CONF_TENANCY_ID]
        tenancies, meters = await asyncio.gather(self.api.tenancies(), self.api.meters(tenancy_id))
        tenancy = next((t for t in tenancies if t.id == tenancy_id), None)
        if tenancy is None:
            raise ConfigEntryAuthFailed("The Techem home is no longer available to this account")
        periods = ReportPeriods.ending_before(dt_util.now().date(), tenancy)
        measured = {q for meter in meters for q in meter.quantities}
        quantities = sorted(measured & CONSUMPTION_QUANTITIES.keys())
        climate_quantities = sorted(measured & CLIMATE_QUANTITIES.keys())
        readings, climate = await asyncio.gather(
            asyncio.gather(*(self._fetch_quantity(tenancy_id, q, periods) for q in quantities)),
            asyncio.gather(
                *(self._fetch_climate(tenancy_id, q, periods) for q in climate_quantities)
            ),
        )
        return TechemData(
            tenancy=tenancy,
            meters={meter.id: meter for meter in meters},
            quantities=dict(zip(quantities, readings, strict=True)),
            climate={
                q: report
                for q, report in zip(climate_quantities, climate, strict=True)
                if report is not None
            },
        )

    async def _fetch_climate(
        self, tenancy_id: int, quantity: str, periods: ReportPeriods
    ) -> ConsumptionReport | None:
        """Fetch yesterday's room averages, skipping quantities Techem won't report."""
        if periods.day is None:
            return None
        query = ConsumptionQuery(tenancy_id, quantity, periods.day.start, periods.day.end, "room")
        try:
            return await self.api.consumption(query)
        except TechemAuthError:
            raise
        except TechemError as err:
            _LOGGER.debug("Techem did not report %s: %s", quantity, err)
            return None

    async def _fetch_quantity(
        self, tenancy_id: int, quantity: str, periods: ReportPeriods
    ) -> QuantityData:
        async def report(
            period: Period | None, group_by: str | None = None, *comparisons: str
        ) -> ConsumptionReport | None:
            if period is None:
                return None
            return await self.api.consumption(
                ConsumptionQuery(
                    tenancy_id, quantity, period.start, period.end, group_by, comparisons
                )
            )

        year, week, month, month_by_meter = await asyncio.gather(
            report(periods.year, None, COMPARISON_PREVIOUS_YEAR),
            report(periods.week, None, COMPARISON_PREVIOUS_PERIOD),
            report(
                periods.month,
                "room",
                COMPARISON_PREVIOUS_PERIOD,
                COMPARISON_PREVIOUS_YEAR,
                COMPARISON_PROPERTY_AVERAGE,
            ),
            report(periods.month, "meter"),
        )
        return QuantityData(
            year=year and year.total,
            week=week and week.total,
            week_days=periods.week.days if periods.week else 0,
            month=month,
            month_by_meter=month_by_meter,
        )


async def _translate_errors[T](awaitable: Awaitable[T]) -> T:
    """Map client errors to the exceptions Home Assistant expects."""
    try:
        return await awaitable
    except TechemAuthError as err:
        raise ConfigEntryAuthFailed(f"Techem rejected the sign-in: {err}") from err
    except TechemError as err:
        raise UpdateFailed(f"Could not fetch Techem data: {err}") from err
