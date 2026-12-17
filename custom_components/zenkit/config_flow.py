"""Config flow for Zenkit integration."""

from __future__ import annotations

import logging
from urllib.parse import urlsplit
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import Zenkit
from .const import (
    CONF_COMPLETED_DAYS,
    DEFAULT_COMPLETED_DAYS,
    CONF_LIST_TYPES,
    CONF_SHOPPING_LIST,
    DOMAIN,
    OPTIONAL_LIST_TYPES,
    ZENKIT_URL,
    ZENKIT_URLS,
)
from .coordinator import ZenkitConfigEntry, is_synced
from .exceptions import CannotConnectException, CannotLoginException

_LOGGER = logging.getLogger(__name__)


def _list_types_field(current: list[str]) -> dict:
    """Choose whether projects and databases are synced, other types always are."""
    return {
        vol.Optional(CONF_LIST_TYPES, default=current): SelectSelector(
            SelectSelectorConfig(
                options=OPTIONAL_LIST_TYPES,
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key=CONF_LIST_TYPES,
            )
        ),
    }


def _shopping_list_field(lists: list[dict], current: str | None) -> dict:
    """Choose the list for Assist's shopping list sentences, see assist.py."""
    options = [
        SelectOptionDict(value=zenkit_list["uuid"], label=zenkit_list["name"])
        for zenkit_list in sorted(lists, key=lambda item: item["name"].casefold())
    ]
    return {
        vol.Optional(
            CONF_SHOPPING_LIST,
            description={"suggested_value": current} if current else None,
        ): SelectSelector(
            SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
        ),
    }


def _url_field(current: str) -> dict:
    """Choose the Zenkit host, one of the cloud's or any other, e.g. on-premises."""
    return {
        vol.Required(CONF_URL, default=current): SelectSelector(
            SelectSelectorConfig(
                options=ZENKIT_URLS,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
    }


def normalize_url(value: str) -> str | None:
    """The host URL without a trailing slash or /api/v1, None if it is no URL."""
    url = value.strip().rstrip("/")
    url = url.removesuffix("/api/v1").rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return url


STEP_USER_DATA_SCHEMA = vol.Schema(
    {vol.Required(CONF_TOKEN): str, **_url_field(ZENKIT_URL)}
)


async def _async_login(zk: Zenkit, errors: dict[str, str]) -> dict | None:
    """Log in to check an API key, None and the form error in `errors` on failure."""
    try:
        return await zk.login()
    except (TimeoutError, CannotConnectException):
        errors["base"] = "cannot_connect"
    except CannotLoginException:
        errors["base"] = "invalid_auth"
    except Exception:
        _LOGGER.exception("Unexpected exception")
        errors["base"] = "unknown"
    return None


class ZenkitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Zenkit."""

    VERSION = 2
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Keep the account between the steps."""
        self._zk: Zenkit | None = None
        self._title = ""
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}
        self._lists: list[dict] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ZenkitConfigEntry) -> ZenkitOptionsFlow:
        """Options of a Zenkit account."""
        return ZenkitOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input.get(CONF_URL, ZENKIT_URL))
            if url is None:
                errors[CONF_URL] = "invalid_url"
            else:
                token = user_input[CONF_TOKEN]
                zk = Zenkit(async_get_clientsession(self.hass), token, url)
                user = await _async_login(zk, errors)
                if user is not None:
                    # One entry per Zenkit account
                    await self.async_set_unique_id(str(user["id"]))
                    self._abort_if_unique_id_configured()
                    self._zk = zk
                    self._title = user.get("username", "Zenkit")
                    self._data = {CONF_TOKEN: token, CONF_URL: url}
                    return await self.async_step_list_types()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Ask for a new API key when Zenkit rejects the stored one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check the new API key and store it, it must be of the same account."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            zk = Zenkit(
                async_get_clientsession(self.hass),
                user_input[CONF_TOKEN],
                entry.data.get(CONF_URL, ZENKIT_URL),
            )
            user = await _async_login(zk, errors)
            if user is not None:
                # Entries of old versions may have no unique id, set at setup
                if entry.unique_id is not None:
                    await self.async_set_unique_id(str(user["id"]))
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            description_placeholders={"account": entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host, the API key must work there for the same account."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            if url is None:
                errors[CONF_URL] = "invalid_url"
            else:
                zk = Zenkit(
                    async_get_clientsession(self.hass), entry.data[CONF_TOKEN], url
                )
                user = await _async_login(zk, errors)
                if user is not None:
                    if entry.unique_id is not None:
                        await self.async_set_unique_id(str(user["id"]))
                        self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_URL: url}
                    )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(_url_field(entry.data.get(CONF_URL, ZENKIT_URL))),
            description_placeholders={"account": entry.title},
            errors=errors,
        )

    async def async_step_list_types(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose whether projects and databases are synced."""
        if user_input is None:
            return self.async_show_form(
                step_id="list_types",
                data_schema=vol.Schema(_list_types_field(OPTIONAL_LIST_TYPES)),
            )

        list_types = user_input.get(CONF_LIST_TYPES, OPTIONAL_LIST_TYPES)
        self._options = {CONF_LIST_TYPES: list_types}
        assert self._zk is not None
        try:
            lists = await self._zk.get_lists()
        except Exception as error:  # noqa: BLE001
            # Optional, the options flow can choose it later
            _LOGGER.warning("Failed to fetch lists: %s", error)
            lists = []
        self._lists = [
            zenkit_list for zenkit_list in lists if is_synced(zenkit_list, list_types)
        ]
        return await self.async_step_shopping_list()

    async def async_step_shopping_list(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the list for Assist's shopping list sentences, skipped without lists."""
        if user_input is not None or not self._lists:
            return self.async_create_entry(
                title=self._title,
                data=self._data,
                options={**self._options, **(user_input or {})},
            )

        return self.async_show_form(
            step_id="shopping_list",
            data_schema=vol.Schema(_shopping_list_field(self._lists, None)),
        )


class ZenkitOptionsFlow(OptionsFlowWithReload):
    """Choose the synced list types, completed items and the list for Assist."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the lists of the account and the host."""
        entry: ZenkitConfigEntry = self.config_entry
        current_url = entry.data.get(CONF_URL, ZENKIT_URL)
        errors: dict[str, str] = {}
        if user_input is not None:
            options = dict(user_input)
            url = normalize_url(options.pop(CONF_URL, current_url))
            # The number selector returns a float
            options[CONF_COMPLETED_DAYS] = int(options.get(CONF_COMPLETED_DAYS) or 0)
            if url is None:
                errors[CONF_URL] = "invalid_url"
            elif url != current_url:
                await self._async_change_url(entry, url, errors)
            if not errors:
                if url != current_url and options == dict(entry.options):
                    # Only changed options reload the entry
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(data=options)

        coordinator = getattr(entry, "runtime_data", None)
        lists = coordinator.lists if coordinator is not None else []
        schema = vol.Schema(
            {
                **_url_field(current_url),
                **_list_types_field(
                    entry.options.get(CONF_LIST_TYPES, OPTIONAL_LIST_TYPES)
                ),
                vol.Optional(
                    CONF_COMPLETED_DAYS,
                    default=entry.options.get(
                        CONF_COMPLETED_DAYS, DEFAULT_COMPLETED_DAYS
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=365, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                **_shopping_list_field(lists, entry.options.get(CONF_SHOPPING_LIST)),
            }
        )
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

    async def _async_change_url(
        self, entry: ZenkitConfigEntry, url: str, errors: dict[str, str]
    ) -> None:
        """Store a new host, the API key must work there for the same account."""
        zk = Zenkit(async_get_clientsession(self.hass), entry.data[CONF_TOKEN], url)
        user = await _async_login(zk, errors)
        if user is None:
            return
        if entry.unique_id is not None and str(user["id"]) != entry.unique_id:
            errors["base"] = "wrong_account"
            return
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_URL: url}
        )
