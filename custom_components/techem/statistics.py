"""Import Techem's daily readings as long-term statistics.

Techem reports a day late, so the sensors record consumption on the wrong day.
The imported statistics put each day's consumption at the start of that day,
and fill in the history back to the first day Techem has data for. They can be
picked in the Energy dashboard and in statistics graphs.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .api import TechemApi
from .const import DOMAIN
from .models import ConsumptionQuery, ConsumptionReport, Period, Tenancy
from .quantities import quantity_name, unit, unit_class

_LOGGER = logging.getLogger(__name__)

# Days fetched per request when catching up on history.
CHUNK_DAYS = 366


def _complete_days(report: ConsumptionReport) -> list[tuple[datetime, float | None]]:
    """Return the days of a daily report up to the first incomplete one."""
    assert report.total is not None
    days = []
    for i, timestamp in enumerate(report.timestamps):
        if i < len(report.partial) and report.partial[i]:
            break
        days.append((timestamp, report.total.values[i]))
    return days


def statistic_id(home_id: str, quantity: str) -> str:
    return f"{DOMAIN}:{slugify(f'{home_id}_{quantity}')}"


async def async_import_daily_statistics(
    hass: HomeAssistant,
    api: TechemApi,
    tenancy: Tenancy,
    home_id: str,
    quantity: str,
    yesterday: date,
) -> None:
    """Add the complete days since the last import to the statistics of a quantity."""
    stat_id = statistic_id(home_id, quantity)
    last = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1, stat_id, False, {"sum"}
    )
    if rows := last.get(stat_id):
        start = dt_util.as_local(dt_util.utc_from_timestamp(rows[0]["start"])).date()
        start += timedelta(days=1)
        total = rows[0]["sum"] or 0.0
    else:
        start, total = tenancy.data_from, 0.0
    end = min(yesterday, tenancy.data_to)

    statistics: list[StatisticData] = []
    techem_unit: str | None = None
    while start <= end:
        period = Period(start, min(end, start + timedelta(days=CHUNK_DAYS - 1)))
        report = await api.consumption(
            ConsumptionQuery(tenancy.id, quantity, period.start, period.end, resolution="day")
        )
        if report.total is None:
            break
        techem_unit = report.total.unit
        days = _complete_days(report)
        for timestamp, value in days:
            if value is not None:
                total += value
                statistics.append(StatisticData(start=timestamp, sum=total))
        if len(days) < len(report.timestamps):
            break  # Later days are not complete yet.
        start = period.end + timedelta(days=1)

    if not statistics or techem_unit is None:
        return
    ha_unit = unit(techem_unit)
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=f"Techem {quantity_name(quantity)}",
            source=DOMAIN,
            statistic_id=stat_id,
            unit_class=unit_class(ha_unit),
            unit_of_measurement=ha_unit,
        ),
        statistics,
    )
    _LOGGER.debug("Imported %d days of %s statistics", len(statistics), quantity)
