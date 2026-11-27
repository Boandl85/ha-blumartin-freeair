"""Config flow for bluMartin freeAir."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback

from .const import CONF_LOCAL, CONF_PASSWORD, CONF_PORT, CONF_SERIAL_NO, DEFAULT_PORT, DOMAIN
from .freeair import FreeAirAuthError, FreeAirClient, FreeAirError

_LOGGER = logging.getLogger(__name__)

PORT = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))


async def _validate_cloud(hass: HomeAssistant, serial_no: str, password: str) -> str | None:
    """Return an error key, or None when the cloud accepts the credentials."""
    client = FreeAirClient(serial_no, password)
    try:
        await hass.async_add_executor_job(client.fetch)
    except FreeAirAuthError:
        return "invalid_auth"
    except FreeAirError as err:
        _LOGGER.debug("Cloud check for %s failed: %s", serial_no, err)
        return "cannot_connect"
    except Exception:  # decryption of unexpected data etc.
        _LOGGER.exception("Unexpected error while checking freeAir %s", serial_no)
        return "unknown"
    return None


class FreeAirConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one freeAir unit."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> FreeAirOptionsFlow:
        return FreeAirOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            serial_no = str(user_input[CONF_SERIAL_NO]).strip()
            await self.async_set_unique_id(serial_no)
            self._abort_if_unique_id_configured()

            if not user_input[CONF_LOCAL]:
                if error := await _validate_cloud(
                    self.hass, serial_no, user_input[CONF_PASSWORD]
                ):
                    errors["base"] = error

            if not errors:
                return self.async_create_entry(
                    title=f"freeAir {serial_no}",
                    data={
                        CONF_SERIAL_NO: serial_no,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_LOCAL: user_input[CONF_LOCAL],
                        CONF_PORT: user_input[CONF_PORT],
                    },
                )

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SERIAL_NO, default=defaults.get(CONF_SERIAL_NO, vol.UNDEFINED)
                ): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_LOCAL, default=defaults.get(CONF_LOCAL, False)): bool,
                vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): PORT,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await _validate_cloud(
                self.hass, entry.data[CONF_SERIAL_NO], user_input[CONF_PASSWORD]
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"serial_no": entry.data[CONF_SERIAL_NO]},
            errors=errors,
        )


class FreeAirOptionsFlow(OptionsFlow):
    """Switch between cloud and local mode."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        entry = self.config_entry
        local = entry.options.get(CONF_LOCAL, entry.data.get(CONF_LOCAL, False))
        port = entry.options.get(CONF_PORT, entry.data.get(CONF_PORT, DEFAULT_PORT))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCAL, default=local): bool,
                    vol.Required(CONF_PORT, default=port): PORT,
                }
            ),
        )
