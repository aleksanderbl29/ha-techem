"""Config flow for Techem integration."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import TechemApi, TechemAuth, TechemAuthError, TechemClient, TechemError
from .const import (
    CONF_COUNTRY,
    CONF_REFRESH_TOKEN,
    CONF_STORE_PASSWORD,
    CONF_TENANCY_ID,
    COUNTRIES,
    DOMAIN,
)
from .models import Tenancy

PASSWORD_FIELDS = {
    vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    vol.Required(CONF_STORE_PASSWORD, default=True): bool,
}
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_COUNTRY, default="dk"): vol.In(
            {code: country["name"] for code, country in COUNTRIES.items()}
        ),
        vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
        **PASSWORD_FIELDS,
    }
)
REAUTH_SCHEMA = vol.Schema(PASSWORD_FIELDS)


class TechemConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sign in to Techem and choose the tenancy to monitor."""

    VERSION = 2

    def __init__(self) -> None:
        self._entry_data: dict[str, Any] = {}
        self._tenancies: dict[int, Tenancy] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the country and credentials."""
        errors = await self._sign_in(user_input) if user_input else {}
        if user_input and not errors:
            return await self.async_step_tenancy()
        suggested = {k: v for k, v in (user_input or {}).items() if k != CONF_PASSWORD}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, suggested),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after Techem rejected the stored session."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password of the configured account."""
        entry = self._get_reauth_entry()
        errors = {}
        if user_input:
            account = {k: entry.data[k] for k in (CONF_COUNTRY, CONF_EMAIL)}
            if not (errors := await self._sign_in({**account, **user_input})):
                return await self.async_step_tenancy()
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                REAUTH_SCHEMA,
                {CONF_STORE_PASSWORD: entry.data.get(CONF_STORE_PASSWORD, True)},
            ),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def async_step_tenancy(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the tenancy when the account has several."""
        if self.source == SOURCE_REAUTH:
            configured = self._get_reauth_entry().data.get(CONF_TENANCY_ID)
            if configured is not None:
                if configured not in self._tenancies:
                    return self.async_abort(reason="wrong_account")
                return await self._async_finish(self._tenancies[configured])
        if len(self._tenancies) == 1:
            return await self._async_finish(next(iter(self._tenancies.values())))
        if user_input:
            return await self._async_finish(self._tenancies[int(user_input[CONF_TENANCY_ID])])
        return self.async_show_form(
            step_id="tenancy",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TENANCY_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {"value": str(t.id), "label": t.address}
                                for t in self._tenancies.values()
                            ]
                        )
                    )
                }
            ),
        )

    async def _sign_in(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        """Sign in, list the tenancies and remember what the entry will store."""
        client = TechemClient(async_get_clientsession(self.hass), user_input[CONF_COUNTRY])
        try:
            tokens = await client.sign_in(user_input[CONF_EMAIL], user_input[CONF_PASSWORD])
            auth = TechemAuth(client, tokens=tokens, on_refresh_token=self._set_refresh_token)
            self._set_refresh_token(tokens.refresh_token)
            tenancies = await TechemApi(client, auth).tenancies()
        except TechemAuthError:
            return {"base": "invalid_auth"}
        except TechemError:
            return {"base": "cannot_connect"}
        if not tenancies:
            return {"base": "no_tenancies"}
        self._tenancies = {t.id: t for t in tenancies}
        self._entry_data |= {
            CONF_COUNTRY: user_input[CONF_COUNTRY],
            CONF_EMAIL: user_input[CONF_EMAIL],
            CONF_STORE_PASSWORD: user_input[CONF_STORE_PASSWORD],
        }
        if user_input[CONF_STORE_PASSWORD]:
            self._entry_data[CONF_PASSWORD] = user_input[CONF_PASSWORD]
        return {}

    def _set_refresh_token(self, refresh_token: str) -> None:
        self._entry_data[CONF_REFRESH_TOKEN] = refresh_token

    async def _async_finish(self, tenancy: Tenancy) -> ConfigFlowResult:
        data = {**self._entry_data, CONF_TENANCY_ID: tenancy.id}
        unique_id = str(tenancy.id)
        if self.source != SOURCE_REAUTH:
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=tenancy.address, data=data)
        entry = self._get_reauth_entry()
        if any(
            other.unique_id == unique_id and other.entry_id != entry.entry_id
            for other in self._async_current_entries(include_ignore=False)
        ):
            return self.async_abort(reason="already_configured")
        kept = {k: v for k, v in entry.data.items() if k != CONF_PASSWORD}
        return self.async_update_reload_and_abort(
            entry, unique_id=unique_id, data={**kept, **data}
        )
