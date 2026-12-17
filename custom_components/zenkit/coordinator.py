"""The Zenkit coordinator."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

try:
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:
    # Home Assistant before 2026.12 logs it at error level like any UpdateFailed
    UpdateFailedUnreachable = UpdateFailed

from .const import (
    COMPLETED_UPDATE_INTERVAL,
    CONF_COMPLETED_DAYS,
    DEFAULT_COMPLETED_DAYS,
    CONF_LIST_TYPES,
    DOMAIN,
    OPTIONAL_LIST_TYPES,
    UPDATE_INTERVAL,
    USER_UPDATE_INTERVAL,
)
from .api import Zenkit
from .exceptions import (
    CannotConnectException,
    CannotLoginException,
    RateLimitedException,
)

_LOGGER = logging.getLogger(__name__)
# Device model translation keys by list resourceType, others are "list"
LIST_MODELS = {"taskList": "task_list", "project": "project", "database": "database"}

type ZenkitConfigEntry = ConfigEntry[ZenkitDataUpdateCoordinator]


def auth_failed() -> ConfigEntryAuthFailed:
    """The error that makes Home Assistant start the reauth flow."""
    return ConfigEntryAuthFailed(
        translation_domain=DOMAIN, translation_key="invalid_auth"
    )


def is_synced(zenkit_list: dict, list_types: list[str]) -> bool:
    """Projects and databases only if in list_types, other types always."""
    resource_type = zenkit_list.get("resourceType")
    return resource_type not in OPTIONAL_LIST_TYPES or resource_type in list_types


def is_unreachable(error: BaseException) -> bool:
    """Whether an error means Zenkit could not be reached, not that it refused."""
    return isinstance(error, (CannotConnectException, TimeoutError))


def device_info_dict(info: DeviceInfo) -> dict[str, Any]:
    """The set fields of a device info, for unpacking and reading them.

    DeviceInfo is a TypedDict up to Home Assistant 2026.11 and a dataclass from
    2026.12, whose dict-style use is deprecated and stops working in 2027.12. Once
    the minimum version is 2026.12, use `info.as_dict()` and the attributes instead.
    """
    if (as_dict := getattr(info, "as_dict", None)) is not None:
        return as_dict()
    return dict(info)


class ZenkitDataUpdateCoordinator(DataUpdateCoordinator[dict]):
    """Class to manage fetching Zenkit data."""

    def __init__(
        self,
        hass: HomeAssistant,
        zk: Zenkit,
        user: dict | None = None,
        config_entry: ZenkitConfigEntry | None = None,
    ) -> None:
        """Initialize global Zenkit data updater."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
            always_update=True,
        )
        self.zk = zk
        # Scopes the device identifiers, two accounts may share a list (#33)
        self.entry_id = config_entry.entry_id if config_entry else ""
        # Registered at setup, before the devices linked to it
        self.account_device_id: str | None = None
        # Translated device models by translation key, loaded at setup
        self.models: dict[str, str] = {}
        # The lists, refetched with the account data, None until fetched once
        self._lists: list[dict] | None = None
        self._lists_updated: datetime | None = None
        # Short ids of lists whose last fetch failed, their entities are unavailable
        self.failed_lists: set[str] = set()
        # Entries completed in the last completed_days per list short id, kept
        # apart from the open entries in data, which sensors and calendar use.
        # Only with the option, fetched every COMPLETED_UPDATE_INTERVAL and after
        # a write to the list
        self.completed_entries: dict[str, list[dict]] = {}
        self._completed_updated: datetime | None = None
        # The account of the API key and its organization, from login, refreshed
        # every USER_UPDATE_INTERVAL, the first update fetches the organization
        self.user = user
        self.organization: dict | None = None
        self.organization_members: int | None = None
        self._account_updated: datetime | None = None
        # None while the count could not be fetched
        self.unread_notifications: int | None = None

    async def _async_update_data(self) -> dict:
        """Fetch items from Zenkit."""

        await self._async_fetch_lists()

        lists_entries = dict()
        errors: list[Exception] = []
        fetch_completed = self.completed_days > 0 and (
            self._completed_updated is None
            or dt_util.utcnow() - self._completed_updated
            >= timedelta(seconds=COMPLETED_UPDATE_INTERVAL)
        )
        for list in self.lists:
            list_shortId = list["shortId"]
            if list_shortId not in self.zk.elements:
                # Entities fall back to heuristics until the fields are known
                try:
                    await self.zk.get_list_elements(list_shortId)
                except Exception:
                    _LOGGER.warning(
                        "Failed to fetch fields for list %s (%s)",
                        list["name"],
                        list_shortId,
                    )
            # A failing list only makes its own entity unavailable
            try:
                lists_entries[list_shortId] = await self._async_get_entries(
                    list_shortId, list["name"]
                )
                if fetch_completed:
                    await self._async_fetch_completed(list_shortId, list["name"])
            except CannotLoginException as error:
                # The API key was revoked, Home Assistant starts the reauth flow
                raise auth_failed() from error
            except RateLimitedException as error:
                # The limit is per account, the other lists would fail as well
                raise UpdateFailed(
                    "Rate limited by Zenkit", retry_after=error.retry_after
                ) from error
            except Exception as error:
                errors.append(error)

        if self.lists and not lists_entries:
            if all(is_unreachable(error) for error in errors):
                # Logged at info level, e.g. while the network is down
                raise UpdateFailedUnreachable("Zenkit is unreachable") from errors[-1]
            raise UpdateFailed("Failed to fetch entries of all lists")
        if fetch_completed:
            self._completed_updated = dt_util.utcnow()

        if (
            self._account_updated is None
            or dt_util.utcnow() - self._account_updated
            >= (timedelta(seconds=USER_UPDATE_INTERVAL))
        ):
            await self._async_fetch_account()
        await self._async_fetch_unread_notifications()
        return lists_entries

    async def _async_fetch_account(self) -> None:
        """Fetch the account and organization, keeps the last known data on error."""
        try:
            self.user = await self.zk.login()
            organization_id = self.user["organizationId"]
            self.organization = await self.zk.get_organization(organization_id)
            self.organization_members = await self.zk.get_organization_members_count(
                organization_id
            )
        except CannotLoginException as error:
            raise auth_failed() from error
        except Exception as error:
            _LOGGER.warning("Failed to fetch account data: %s", error)
            return
        self._account_updated = dt_util.utcnow()

    async def _async_fetch_lists(self) -> None:
        """Fetch the lists every USER_UPDATE_INTERVAL, keeps the known ones on error.

        Entities and devices follow added, removed and renamed lists by listening
        to the coordinator, see entity.async_add_list_entities.
        """
        if (
            self._lists is not None
            and self._lists_updated is not None
            and dt_util.utcnow() - self._lists_updated
            < timedelta(seconds=USER_UPDATE_INTERVAL)
        ):
            return
        try:
            lists = await self.zk.get_lists()
        except CannotLoginException as error:
            raise auth_failed() from error
        except Exception as error:
            if self._lists is None and is_unreachable(error):
                raise UpdateFailedUnreachable("Zenkit is unreachable") from error
            if self._lists is None:
                raise UpdateFailed("Failed to fetch lists") from error
            # Retried on the next poll
            _LOGGER.warning("Failed to fetch lists: %s", error)
            return
        lists = [list for list in lists if self._synced(list)]
        removed = {list["shortId"] for list in self._lists or []} - {
            list["shortId"] for list in lists
        }
        for short_id in removed:
            self.zk.elements.pop(short_id, None)
            self.failed_lists.discard(short_id)
            self.completed_entries.pop(short_id, None)
        self._lists = lists
        self._lists_updated = dt_util.utcnow()
        _LOGGER.debug("Fetched %s lists", len(lists))

    def _synced(self, zenkit_list: dict) -> bool:
        """Projects and databases only if chosen in the options, other types always."""
        options = self.config_entry.options if self.config_entry else {}
        return is_synced(zenkit_list, options.get(CONF_LIST_TYPES, OPTIONAL_LIST_TYPES))

    @property
    def completed_days(self) -> int:
        """Days completed entries are shown for, 0 if they are not shown."""
        options = self.config_entry.options if self.config_entry else {}
        days = options.get(CONF_COMPLETED_DAYS)
        return DEFAULT_COMPLETED_DAYS if days is None else int(days)

    @property
    def lists(self) -> list[dict]:
        """The lists of the last successful fetch."""
        return self._lists or []

    def get_list(self, list_short_id: str) -> dict | None:
        """The list with this short id, None if it was removed."""
        return next(
            (list for list in self.lists if list["shortId"] == list_short_id), None
        )

    async def _async_fetch_unread_notifications(self) -> None:
        """Fetch the unread notification count, None on error."""
        try:
            self.unread_notifications = await self.zk.get_unread_notifications_count()
        except Exception as error:
            _LOGGER.warning("Failed to fetch notifications: %s", error)
            self.unread_notifications = None

    @property
    def account_identifier(self) -> tuple[str, str] | None:
        """Device identifier of the account, None without user."""
        if self.user is None:
            return None
        return (DOMAIN, f"{self.entry_id}_account_{self.user['id']}")

    @property
    def device_info(self) -> DeviceInfo | None:
        """The Zenkit account as a service device with the account entities."""
        if self.user is None:
            return None
        return DeviceInfo(
            identifiers={self.account_identifier},
            name=self.user.get("displayname") or self.user["username"],
            manufacturer="Zenkit",
            model=self._model("account"),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=self.zk.url,
        )

    @property
    def organization_device_info(self) -> DeviceInfo | None:
        """The organization of the account, None if the account has none."""
        organization_id = (self.user or {}).get("organizationId")
        if organization_id is None:
            return None
        name = (self.organization or {}).get("name")
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.entry_id}_organization_{organization_id}")},
            # The organization may be unknown if its fetch failed at setup
            name=name or None,
            translation_key=None if name else "organization",
            manufacturer="Zenkit",
            model=self._model("organization"),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=self.zk.url,
            **self._via_account(),
        )

    def list_device_info(self, zenkit_list: dict) -> DeviceInfo:
        """A Zenkit list with its todo, calendar and sensor entities."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.entry_id}_list_{zenkit_list['uuid']}")},
            name=zenkit_list["name"],
            manufacturer="Zenkit",
            model=self._model(LIST_MODELS.get(zenkit_list.get("resourceType"), "list")),
            # A device, not a service as the account, clears it on older devices
            entry_type=None,
            configuration_url=self.zk.url,
            **self._via_account(),
        )

    def _model(self, key: str) -> str:
        """The translated device model, the key before translations are loaded."""
        return self.models.get(key, key)

    def _via_account(self) -> dict[str, Any]:
        """Link a device to the account device, once it is registered."""
        if self.account_device_id is None:
            return {}
        return {"via_device_id": self.account_device_id}

    @property
    def device_identifiers(self) -> set[tuple[str, str]]:
        """Identifiers of all current devices, others are stale."""
        devices = [self.device_info, self.organization_device_info]
        devices += [self.list_device_info(list) for list in self.lists]
        return {
            identifier
            for device in devices
            if device is not None
            for identifier in device_info_dict(device)["identifiers"]
        }

    async def async_refresh_list(self, list_short_id: str) -> None:
        """Fetch the entries of one list, e.g. after a write to it."""
        name = (self.get_list(list_short_id) or {}).get("name", list_short_id)
        entries = await self._async_fetch_entries(list_short_id, name)
        if entries is not None and self.completed_days > 0:
            try:
                await self._async_fetch_completed(list_short_id, name)
            except (CannotLoginException, RateLimitedException) as error:
                # Raised by the next poll, which handles them for all lists
                _LOGGER.warning(
                    "Failed to fetch completed entries for list %s (%s): %s",
                    name,
                    list_short_id,
                    error,
                )
        data = {
            short_id: list_entries
            for short_id, list_entries in (self.data or {}).items()
            if short_id != list_short_id
        }
        if entries is not None:
            data[list_short_id] = entries
        self.async_set_updated_data(data)

    async def async_force_refresh(self) -> None:
        """Fetch the lists, their fields and entries and the account now."""
        self.zk.elements.clear()
        self._lists_updated = None
        self._account_updated = None
        self._completed_updated = None
        await self.async_refresh()

    async def _async_fetch_entries(
        self, list_short_id: str, name: str
    ) -> list[dict] | None:
        """Fetch the entries of a list, None and marked as failed on error."""
        try:
            return await self._async_get_entries(list_short_id, name)
        except CannotLoginException:
            # While polling the coordinator starts the reauth flow instead
            _LOGGER.warning(
                "Failed to fetch entries for list %s (%s): API key rejected",
                name,
                list_short_id,
            )
            self.failed_lists.add(list_short_id)
            return None
        except Exception:
            return None

    async def _async_get_entries(self, list_short_id: str, name: str) -> list[dict]:
        """Fetch the entries of a list, raises and marks it as failed on error.

        A rejected API key is raised as is, the caller decides how to handle it.
        """
        try:
            entries = await self.zk.get_list_entries(list_short_id)
        except CannotLoginException:
            raise
        except Exception as error:
            # An unreachable Zenkit is logged once by the coordinator, at info level
            _LOGGER.log(
                logging.INFO if is_unreachable(error) else logging.WARNING,
                "Failed to fetch entries for list %s (%s): %s",
                name,
                list_short_id,
                error,
            )
            self.failed_lists.add(list_short_id)
            raise
        self.failed_lists.discard(list_short_id)
        _LOGGER.debug(
            "Fetched %s entries for list %s (%s)", len(entries), name, list_short_id
        )
        return entries

    async def _async_fetch_completed(self, list_short_id: str, name: str) -> None:
        """Fetch the recently completed entries of a list, keeps the last on error.

        A rejected API key and a rate limit are raised, as for the open entries.
        """
        since = dt_util.utcnow() - timedelta(days=self.completed_days)
        try:
            entries = await self.zk.get_completed_entries(list_short_id, since)
        except (CannotLoginException, RateLimitedException):
            raise
        except Exception as error:
            # The open entries are still shown, retried on the next poll
            _LOGGER.log(
                logging.INFO if is_unreachable(error) else logging.WARNING,
                "Failed to fetch completed entries for list %s (%s): %s",
                name,
                list_short_id,
                error,
            )
            return
        self.completed_entries[list_short_id] = entries
