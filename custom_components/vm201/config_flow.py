"""Config, reconfigure, options, and reauth flows for VM201."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from aiohttp import ClientSession
from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_HTTP_PORT,
    DEFAULT_HTTP_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .pyvm201 import Vm201AuthError, Vm201Client, Vm201ConnectionError


def _schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    values = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=values.get(CONF_HOST, "")): vol.All(
                str, vol.Length(min=1)
            ),
            vol.Optional(
                CONF_HTTP_PORT, default=values.get(CONF_HTTP_PORT, DEFAULT_HTTP_PORT)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Optional(CONF_USERNAME, default=values.get(CONF_USERNAME, "")): str,
            vol.Optional(CONF_PASSWORD): str,
        }
    )


async def _async_validate(hass: HomeAssistant, data: dict[str, Any]) -> None:
    if not data[CONF_HOST].strip():
        raise ValueError("host must not be empty")
    session: ClientSession = async_get_clientsession(hass)
    client = Vm201Client(
        session,
        data[CONF_HOST],
        data.get(CONF_USERNAME, ""),
        data.get(CONF_PASSWORD, ""),
        http_port=data.get(CONF_HTTP_PORT, DEFAULT_HTTP_PORT),
    )
    await client.async_validate_connection()


class Vm201ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle VM201 config entries."""

    VERSION = 3

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await _async_validate(self.hass, user_input)
            except Vm201AuthError:
                errors["base"] = "invalid_auth"
            except Vm201ConnectionError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_host"
            else:
                user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
                host = user_input[CONF_HOST]
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Velleman VM201 ({host})", data=user_input
                )
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input), errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            try:
                await _async_validate(self.hass, data)
            except Vm201AuthError:
                errors["base"] = "invalid_auth"
            except Vm201ConnectionError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_host"
            else:
                self.hass.config_entries.async_update_entry(entry, data=data)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_USERNAME, default=entry.data.get(CONF_USERNAME, "")
                    ): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="unknown")
        errors: dict[str, str] = {}
        if user_input is not None:
            updated_data = {**entry.data, **user_input}
            try:
                await _async_validate(self.hass, updated_data)
            except Vm201AuthError:
                errors["base"] = "invalid_auth"
            except Vm201ConnectionError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_host"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data={**updated_data, CONF_HOST: updated_data[CONF_HOST].strip()},
                    unique_id=updated_data[CONF_HOST].strip(),
                    reason="reconfigure_successful",
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(dict(entry.data) if user_input is None else user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> Vm201OptionsFlow:
        return Vm201OptionsFlow(config_entry)


class Vm201OptionsFlow(config_entries.OptionsFlow):
    """Configure the state polling interval."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL))
                }
            ),
        )
