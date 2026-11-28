"""Config flow for IndyCar Sensor (supports NTT INDYCAR SERIES & INDY NXT)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_CUSTOM_FEED_URL,
    CONF_DATA_SOURCE,
    CONF_LIVE_DELAY,
    CONF_POLL_INTERVAL,
    CONF_SERIES,
    DATA_SOURCE_OPTIONS,
    DEFAULT_DATA_SOURCE,
    DEFAULT_LIVE_DELAY,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    SERIES_META,
)


class IndyCarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IndyCar Sensor."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            source = user_input.get(CONF_DATA_SOURCE, DEFAULT_DATA_SOURCE)
            custom_url = str(user_input.get(CONF_CUSTOM_FEED_URL) or "").strip()
            if source == "custom_url" and not custom_url.startswith(("http://", "https://")):
                errors[CONF_CUSTOM_FEED_URL] = "invalid_url"
            else:
                series = user_input[CONF_SERIES]
                await self.async_set_unique_id(f"{DOMAIN}_{series}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=SERIES_META[series]["label"],
                    data={
                        CONF_SERIES: series,
                        CONF_DATA_SOURCE: source,
                        CONF_CUSTOM_FEED_URL: custom_url,
                        CONF_LIVE_DELAY: int(user_input.get(CONF_LIVE_DELAY, DEFAULT_LIVE_DELAY)),
                        CONF_POLL_INTERVAL: int(user_input.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
                    },
                )

        configured = {e.data.get(CONF_SERIES) for e in self._async_current_entries()}
        options = [
            SelectOptionDict(value=k, label=v["label"])
            for k, v in SERIES_META.items()
            if k not in configured
        ]
        if not options:
            return self.async_abort(reason="already_configured")

        source_opts = [SelectOptionDict(value=k, label=v) for k, v in DATA_SOURCE_OPTIONS.items()]
        schema = vol.Schema(
            {
                vol.Required(CONF_SERIES, default=options[0]["value"]): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                ),
                vol.Required(CONF_DATA_SOURCE, default=DEFAULT_DATA_SOURCE): SelectSelector(
                    SelectSelectorConfig(options=source_opts, mode=SelectSelectorMode.DROPDOWN)
                ),
                vol.Optional(CONF_CUSTOM_FEED_URL, default=""): str,
                vol.Optional(CONF_LIVE_DELAY, default=DEFAULT_LIVE_DELAY): NumberSelector(
                    NumberSelectorConfig(min=0, max=300, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="s")
                ),
                vol.Optional(CONF_POLL_INTERVAL, default=DEFAULT_POLL_INTERVAL): NumberSelector(
                    NumberSelectorConfig(min=5, max=60, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="s")
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> IndyCarOptionsFlow:
        return IndyCarOptionsFlow(config_entry)


class IndyCarOptionsFlow(config_entries.OptionsFlow):
    """Handle IndyCar Sensor options."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            source = user_input.get(CONF_DATA_SOURCE, DEFAULT_DATA_SOURCE)
            custom_url = str(user_input.get(CONF_CUSTOM_FEED_URL) or "").strip()
            if source == "custom_url" and not custom_url.startswith(("http://", "https://")):
                errors[CONF_CUSTOM_FEED_URL] = "invalid_url"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_DATA_SOURCE: source,
                        CONF_CUSTOM_FEED_URL: custom_url,
                        CONF_LIVE_DELAY: int(user_input.get(CONF_LIVE_DELAY, DEFAULT_LIVE_DELAY)),
                        CONF_POLL_INTERVAL: int(user_input.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
                    },
                )

        cur_source = self._entry.options.get(
            CONF_DATA_SOURCE, self._entry.data.get(CONF_DATA_SOURCE, DEFAULT_DATA_SOURCE)
        )
        cur_url = self._entry.options.get(
            CONF_CUSTOM_FEED_URL, self._entry.data.get(CONF_CUSTOM_FEED_URL, "")
        )
        cur_delay = self._entry.options.get(CONF_LIVE_DELAY, self._entry.data.get(CONF_LIVE_DELAY, DEFAULT_LIVE_DELAY))
        cur_poll = self._entry.options.get(CONF_POLL_INTERVAL, self._entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))
        source_opts = [SelectOptionDict(value=k, label=v) for k, v in DATA_SOURCE_OPTIONS.items()]
        schema = vol.Schema(
            {
                vol.Required(CONF_DATA_SOURCE, default=cur_source): SelectSelector(
                    SelectSelectorConfig(options=source_opts, mode=SelectSelectorMode.DROPDOWN)
                ),
                vol.Optional(CONF_CUSTOM_FEED_URL, default=cur_url): str,
                vol.Optional(CONF_LIVE_DELAY, default=cur_delay): NumberSelector(
                    NumberSelectorConfig(min=0, max=300, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="s")
                ),
                vol.Optional(CONF_POLL_INTERVAL, default=cur_poll): NumberSelector(
                    NumberSelectorConfig(min=5, max=60, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="s")
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
