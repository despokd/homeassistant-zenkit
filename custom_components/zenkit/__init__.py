"""The Zenkit integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, ZENKIT_URL
from .api import Zenkit
from .assist import async_setup_shopping_list
from .exceptions import CannotConnectException, CannotLoginException
from .coordinator import (
    ZenkitConfigEntry,
    ZenkitDataUpdateCoordinator,
    auth_failed,
    device_info_dict,
)
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.IMAGE,
    Platform.SENSOR,
    Platform.TODO,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Zenkit actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ZenkitConfigEntry) -> None:
    """Set up Zenkit from a config entry."""

    api_key = entry.data[CONF_TOKEN]
    zk = Zenkit(
        async_get_clientsession(hass), api_key, entry.data.get(CONF_URL, ZENKIT_URL)
    )

    try:
        user = await zk.login()
    except CannotLoginException as error:
        # Starts the reauth flow, see config_flow.async_step_reauth
        raise auth_failed() from error
    except Exception as error:
        if not isinstance(error, (TimeoutError, CannotConnectException)):
            _LOGGER.exception("Unexpected error connecting to Zenkit api")
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from error

    _set_unique_id(hass, entry, str(user["id"]))

    coordinator = ZenkitDataUpdateCoordinator(hass, zk, user, entry)
    coordinator.models = await _async_device_models(hass)
    await coordinator.async_config_entry_first_refresh()
    _register_devices(hass, entry, coordinator)

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def update_list_devices() -> None:
        _update_list_devices(hass, entry, coordinator)

    update_list_devices()
    entry.async_on_unload(coordinator.async_add_listener(update_list_devices))
    async_setup_shopping_list(hass, entry)


def _set_unique_id(hass: HomeAssistant, entry: ConfigEntry, user_id: str) -> None:
    """Set the Zenkit user id on entries created before it was stored."""
    if entry.unique_id is not None:
        return
    if any(
        other.unique_id == user_id
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id
    ):
        _LOGGER.warning("Zenkit account %s is configured more than once", user_id)
        return
    hass.config_entries.async_update_entry(entry, unique_id=user_id)


async def _async_device_models(hass: HomeAssistant) -> dict[str, str]:
    """Device models in the language of HA, HA translates only device names."""
    translations = await async_get_translations(
        hass, hass.config.language, "device", {DOMAIN}
    )
    prefix = f"component.{DOMAIN}.device."
    return {
        key.removeprefix(prefix).removesuffix(".name"): name
        for key, name in translations.items()
        if key.startswith(prefix) and key.endswith(".name")
    }


def _register_devices(
    hass: HomeAssistant,
    entry: ZenkitConfigEntry,
    coordinator: ZenkitDataUpdateCoordinator,
) -> None:
    """Register the account and organization devices, list devices link to them."""
    registry = dr.async_get(hass)
    _migrate_account_device(registry, entry, coordinator)
    account = registry.async_get_or_create(
        config_entry_id=entry.entry_id, **device_info_dict(coordinator.device_info)
    )
    coordinator.account_device_id = account.id
    if (organization := coordinator.organization_device_info) is not None:
        registry.async_get_or_create(
            config_entry_id=entry.entry_id, **device_info_dict(organization)
        )


def _migrate_account_device(
    registry: dr.DeviceRegistry,
    entry: ConfigEntry,
    coordinator: ZenkitDataUpdateCoordinator,
) -> None:
    """Keep the single device of older versions as account device.

    It was identified by the user id only, so its area and name survive.
    """
    old = registry.async_get_device_by_identifier(
        (DOMAIN, str(coordinator.user["id"])), entry.entry_id
    )
    if old is None:
        return
    if registry.async_get_device_by_identifier(
        coordinator.account_identifier, entry.entry_id
    ):
        # E.g. after a downgrade and upgrade, the account device exists already
        registry.async_remove_device(old.id)
        return
    _LOGGER.debug("Migrating device %s to the account device", old.id)
    registry.async_update_device(
        old.id, new_identifiers={coordinator.account_identifier}
    )


@callback
def _update_list_devices(
    hass: HomeAssistant,
    entry: ZenkitConfigEntry,
    coordinator: ZenkitDataUpdateCoordinator,
) -> None:
    """Follow renamed and removed lists, new lists get devices with their entities.

    Removing a device removes its entities from the entity registry.
    """
    registry = dr.async_get(hass)
    current = coordinator.device_identifiers
    list_prefix = f"{entry.entry_id}_list_"
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        is_list = any(
            domain == DOMAIN and identifier.startswith(list_prefix)
            for domain, identifier in device.identifiers
        )
        if is_list and not device.identifiers & current:
            _LOGGER.debug("Removing device %s of a removed list", device.name)
            registry.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )
    for zenkit_list in coordinator.lists:
        info = device_info_dict(coordinator.list_device_info(zenkit_list))
        (identifier,) = info["identifiers"]
        device = registry.async_get_device_by_identifier(identifier, entry.entry_id)
        if device is not None and (
            device.name != info["name"] or device.model != info["model"]
        ):
            # A name given in HA (name_by_user) is kept
            registry.async_update_device(
                device.id, name=info["name"], model=info["model"]
            )


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ZenkitConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing devices of lists that no longer exist."""
    return not device.identifiers & entry.runtime_data.device_identifiers


async def async_unload_entry(hass: HomeAssistant, entry: ZenkitConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """Migrate old entry, see docs/technical/config-entry-versions.md."""
    _LOGGER.debug(
        "Migrating configuration from version %s.%s",
        config_entry.version,
        config_entry.minor_version,
    )

    if config_entry.version > 2:
        # The user has downgraded from a future version
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="newer_version",
            translation_placeholders={"version": str(config_entry.version)},
        )

    new_data = {**config_entry.data}
    if config_entry.version == 1 and config_entry.minor_version < 2:
        new_data["token"] = new_data.pop("api_key")

    if config_entry.version == 1 or config_entry.minor_version < 2:
        await _async_migrate_list_unique_ids(hass, config_entry)

    hass.config_entries.async_update_entry(
        config_entry, data=new_data, version=2, minor_version=2
    )

    _LOGGER.debug(
        "Migration to configuration version %s.%s successful",
        config_entry.version,
        config_entry.minor_version,
    )


async def _async_migrate_list_unique_ids(
    hass: HomeAssistant, config_entry: ConfigEntry
) -> None:
    """Scope the unique ids of list entities to the entry (#33).

    They used the list uuid, which is the same for all accounts sharing a
    workspace. Account entities already start with the entry id.
    """
    prefix = f"{config_entry.entry_id}_"

    @callback
    def migrate(entity: er.RegistryEntry) -> dict[str, str] | None:
        if entity.unique_id.startswith(prefix):
            return None
        return {"new_unique_id": prefix + entity.unique_id}

    await er.async_migrate_entries(hass, config_entry.entry_id, migrate)
