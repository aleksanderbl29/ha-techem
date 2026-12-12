from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.techem.api import TechemAuthError, TechemConnectionError, Tokens
from custom_components.techem.const import (
    CONF_COUNTRY,
    CONF_OBJECT_ID,
    CONF_REFRESH_TOKEN,
    CONF_STORE_PASSWORD,
    CONF_TENANCY_ID,
    DOMAIN,
)
from custom_components.techem.models import Tenancy

HOME = Tenancy(1, "Home 1", date(2026, 1, 1), date(2026, 12, 1))
OTHER_HOME = Tenancy(2, "Home 2", date(2026, 1, 1), date(2026, 12, 1))
USER_INPUT = {
    CONF_COUNTRY: "dk",
    CONF_EMAIL: "a@example.com",
    CONF_PASSWORD: "pw",
    CONF_STORE_PASSWORD: True,
}
ENTRY_DATA = {
    CONF_COUNTRY: "dk",
    CONF_EMAIL: "a@example.com",
    CONF_PASSWORD: "old",
    CONF_STORE_PASSWORD: True,
    CONF_REFRESH_TOKEN: "old-refresh",
    CONF_TENANCY_ID: 1,
}


@pytest.fixture
def techem():
    with (
        patch(
            "custom_components.techem.api.TechemClient.sign_in",
            AsyncMock(return_value=Tokens("access", float("inf"), "refresh")),
        ) as sign_in,
        patch(
            "custom_components.techem.api.TechemApi.tenancies",
            AsyncMock(return_value=[HOME]),
        ) as tenancies,
        patch("custom_components.techem.async_setup_entry", return_value=True),
    ):
        yield SimpleNamespace(sign_in=sign_in, tenancies=tenancies)


async def start(hass, source=config_entries.SOURCE_USER):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": source})


async def test_form_asks_for_country_and_credentials(hass):
    form = await start(hass)
    assert form["type"] is FlowResultType.FORM
    assert set(form["data_schema"].schema) == {
        CONF_COUNTRY,
        CONF_EMAIL,
        CONF_PASSWORD,
        CONF_STORE_PASSWORD,
    }


async def test_single_tenancy_is_selected_automatically(hass, techem):
    result = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home 1"
    assert result["result"].unique_id == "1"
    assert result["data"] == {
        CONF_COUNTRY: "dk",
        CONF_EMAIL: "a@example.com",
        CONF_PASSWORD: "pw",
        CONF_STORE_PASSWORD: True,
        CONF_REFRESH_TOKEN: "refresh",
        CONF_TENANCY_ID: 1,
    }


async def test_password_is_not_stored_when_declined(hass, techem):
    result = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], {**USER_INPUT, CONF_STORE_PASSWORD: False}
    )
    assert CONF_PASSWORD not in result["data"]
    assert result["data"][CONF_REFRESH_TOKEN] == "refresh"


async def test_choose_between_several_tenancies(hass, techem):
    techem.tenancies.return_value = [HOME, OTHER_HOME]
    form = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], USER_INPUT
    )
    assert form["step_id"] == "tenancy"
    result = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_TENANCY_ID: "2"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_TENANCY_ID] == 2


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TechemAuthError(401, "invalid-credentials"), "invalid_auth"),
        (TechemConnectionError("down"), "cannot_connect"),
    ],
)
async def test_sign_in_errors(hass, techem, error, expected):
    techem.sign_in.side_effect = error
    form = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], USER_INPUT
    )
    assert form["errors"] == {"base": expected}


async def test_account_without_tenancies(hass, techem):
    techem.tenancies.return_value = []
    form = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], USER_INPUT
    )
    assert form["errors"] == {"base": "no_tenancies"}


async def test_tenancy_can_only_be_added_once(hass, techem):
    MockConfigEntry(domain=DOMAIN, unique_id="1", version=2, data=ENTRY_DATA).add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(
        (await start(hass))["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_replaces_the_session(hass, techem):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="1", version=2, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    form = await entry.start_reauth_flow(hass)
    assert form["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_PASSWORD: "new", CONF_STORE_PASSWORD: False}
    )
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_REFRESH_TOKEN] == "refresh"
    assert CONF_PASSWORD not in entry.data
    techem.sign_in.assert_awaited_with("a@example.com", "new")


async def test_reauth_lets_a_migrated_entry_choose_its_tenancy(hass, techem):
    techem.tenancies.return_value = [HOME, OTHER_HOME]
    legacy = {k: v for k, v in ENTRY_DATA.items() if k != CONF_TENANCY_ID} | {CONF_OBJECT_ID: "abc"}
    entry = MockConfigEntry(domain=DOMAIN, unique_id="abc", version=2, data=legacy)
    entry.add_to_hass(hass)
    form = await entry.start_reauth_flow(hass)
    form = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_PASSWORD: "pw", CONF_STORE_PASSWORD: True}
    )
    assert form["step_id"] == "tenancy"
    result = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_TENANCY_ID: "2"})
    assert result["reason"] == "reauth_successful"
    assert entry.unique_id == "2"
    assert entry.data[CONF_TENANCY_ID] == 2
    assert entry.data[CONF_OBJECT_ID] == "abc"


async def test_reauth_rejects_another_account(hass, techem):
    techem.tenancies.return_value = [OTHER_HOME]
    entry = MockConfigEntry(domain=DOMAIN, unique_id="1", version=2, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    form = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_PASSWORD: "pw", CONF_STORE_PASSWORD: True}
    )
    assert result["reason"] == "wrong_account"
