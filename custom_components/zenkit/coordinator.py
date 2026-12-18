"""The Zenkit coordinator."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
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
    ENTRIES_LIMIT,
    FULL_FETCH_INTERVAL,
    OPTIONAL_LIST_TYPES,
    SYNC_OVERLAP,
    UPDATE_INTERVAL,
    USER_UPDATE_INTERVAL,
)
from .api import Zenkit
from .elements import entry_updated_at, is_open_entry, is_recently_completed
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


def sort_order(entry: dict) -> Decimal:
    """Get the position of an entry in its list, unknown ones last.

    `sortOrder` comes as a string from `entries/filter/list` and as a number
    from other requests, see docs/zenkit/zenkit-todo.md#entry-order.
    """
    try:
        value = Decimal(str(entry["sortOrder"]))
    except (KeyError, InvalidOperation):
        return Decimal("Infinity")
    return value if value.is_finite() else Decimal("Infinity")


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
        # The entries/sync watermark per list short id, from its last fetch or
        # sync, so a write only syncs the changes of its list
        self.watermarks: dict[str, dict] = {}
        # When each list was last fetched whole, and the fields its entries were
        # sorted into open and completed ones by then. Polls between full fetches
        # only sync the changes
        self._full_fetched: dict[str, datetime] = {}
        self._fetched_elements: dict[str, list[dict] | None] = {}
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
            full = self._full_fetch_due(list_shortId)
            if full or list_shortId not in self.zk.elements:
                # Entities fall back to heuristics until the fields are known,
                # refetched with every full fetch so renamed fields show up
                try:
                    await self.zk.get_list_elements(list_shortId)
                except Exception as error:
                    # Keeps the known fields, an unreachable Zenkit at info level
                    _LOGGER.log(
                        logging.INFO if is_unreachable(error) else logging.WARNING,
                        "Failed to fetch fields for list %s (%s)",
                        list["name"],
                        list_shortId,
                    )
            # A failing list only makes its own entity unavailable
            try:
                entries = None
                if not full:
                    entries = await self._async_sync_entries(list_shortId, list["name"])
                if entries is None:
                    entries = await self._async_get_entries(list_shortId, list["name"])
                    if fetch_completed or (full and self.completed_days > 0):
                        await self._async_fetch_completed(list_shortId, list["name"])
                    self._fetched(list_shortId, entries)
                lists_entries[list_shortId] = entries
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
            self.watermarks.pop(short_id, None)
            self._full_fetched.pop(short_id, None)
            self._fetched_elements.pop(short_id, None)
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
        """Update the entries of one list after a write to it.

        Syncs only the entries changed since the list's last fetch or sync, and
        fetches the whole list without a watermark or if the sync fails.
        """
        name = (self.get_list(list_short_id) or {}).get("name", list_short_id)
        try:
            entries = await self._async_sync_entries(list_short_id, name)
        except (CannotLoginException, RateLimitedException):
            # Fetched whole below, which marks only this list as failed
            entries = None
        if entries is not None:
            self.async_set_updated_data({**self.data, list_short_id: entries})
            return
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
            self._fetched(list_short_id, entries)
        else:
            self.watermarks.pop(list_short_id, None)
        self.async_set_updated_data(data)

    def _full_fetch_due(self, list_short_id: str) -> bool:
        """Whether a poll fetches the list whole, its fields included."""
        fetched = self._full_fetched.get(list_short_id)
        return fetched is None or dt_util.utcnow() - fetched >= timedelta(
            seconds=FULL_FETCH_INTERVAL
        )

    def _fetched(self, list_short_id: str, entries: list[dict]) -> None:
        """Note a full fetch of a list, so the next polls sync its changes."""
        self._full_fetched[list_short_id] = dt_util.utcnow()
        self._fetched_elements[list_short_id] = self.zk.elements.get(list_short_id)
        self._set_watermark(list_short_id, entries)

    def _can_sync(self, list_short_id: str) -> bool:
        """Whether the list's entries can be updated by syncing its changes.

        Needs a watermark and the list's entries from a fetch that succeeded,
        sorted with the fields known now: if they changed (e.g. a new done
        option), the unchanged entries may sort differently, so it is fetched
        whole.
        """
        return (
            list_short_id in self.watermarks
            and list_short_id in (self.data or {})
            and list_short_id not in self.failed_lists
            and list_short_id in self._fetched_elements
            and self.zk.elements.get(list_short_id)
            == self._fetched_elements[list_short_id]
        )

    async def _async_sync_entries(
        self, list_short_id: str, name: str
    ) -> list[dict] | None:
        """Get the list's open entries with the changes since its watermark applied.

        None if the list can't be synced or the sync fails, then it is fetched
        whole; a rejected key and a rate limit are raised. A changed entry
        replaces the known one; it is kept among the open or the recently
        completed entries if the filters of those requests would return it, so
        completed and deleted entries drop out. Both stay sorted by `sortOrder`,
        see docs/technical/data-flow.md.
        """
        if not self._can_sync(list_short_id):
            return None
        try:
            changed, watermark = await self.zk.sync_entries(
                list_short_id, self.watermarks[list_short_id]
            )
        except (CannotLoginException, RateLimitedException):
            raise
        except Exception as error:
            _LOGGER.debug(
                "Failed to sync entries of list %s (%s), fetching all: %s",
                name,
                list_short_id,
                error,
            )
            return None

        # The newest state per entry, a batch lists the newest first
        latest: dict[str, dict] = {}
        for entry in changed:
            uuid = entry.get("uuid")
            known = latest.get(uuid)
            if uuid and (known is None or _changed_after(entry, known)):
                latest[uuid] = entry

        elements = self.zk.elements.get(list_short_id)
        entries = _merge(
            self.data[list_short_id],
            latest,
            lambda entry: is_open_entry(entry, elements),
        )
        if self.completed_days > 0 and list_short_id in self.completed_entries:
            since = dt_util.utcnow() - timedelta(days=self.completed_days)
            # One page at most, as fetched by get_completed_entries
            self.completed_entries[list_short_id] = _merge(
                self.completed_entries[list_short_id],
                latest,
                lambda entry: is_recently_completed(entry, elements, since),
            )[:ENTRIES_LIMIT]
        self.watermarks[list_short_id] = watermark
        self.failed_lists.discard(list_short_id)
        _LOGGER.debug(
            "Synced %s changed entries for list %s (%s)",
            len(latest),
            name,
            list_short_id,
        )
        return entries

    def _set_watermark(self, list_short_id: str, entries: list[dict]) -> None:
        """Start the list's next sync at its newest entry, less SYNC_OVERLAP.

        Every later change has a newer `updated_at`, and syncing an entry again
        changes nothing. A newer watermark from an earlier sync is kept: it was
        reached before this fetch, so the fetch holds every change up to it, and
        the newest fetched entry may be older, e.g. after a delete. A list
        without either has no watermark, so a write fetches it whole.
        """
        times = [
            time
            for entry in (*entries, *self.completed_entries.get(list_short_id, []))
            if (time := entry_updated_at(entry)) is not None
        ]
        known = self.watermarks.get(list_short_id)
        known_time = entry_updated_at(known) if known is not None else None
        if not times:
            if known_time is None:
                self.watermarks.pop(list_short_id, None)
            return
        start = max(times) - timedelta(seconds=SYNC_OVERLAP)
        if known_time is not None and known_time > start:
            return
        self.watermarks[list_short_id] = {
            "id": 0,
            "updated_at": start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.")
            + f"{start.microsecond // 1000:03d}Z",
        }

    async def async_force_refresh(self) -> None:
        """Fetch the lists, their fields and entries and the account now."""
        self.zk.elements.clear()
        self._full_fetched.clear()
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


def _changed_after(entry: dict, other: dict) -> bool:
    """Whether an entry is the same or a newer state than another of it."""
    time, other_time = entry_updated_at(entry), entry_updated_at(other)
    return other_time is None or (time is not None and time >= other_time)


def _merge(entries: list[dict], changed: dict[str, dict], keep) -> list[dict]:
    """Replace entries by their changed state, keep those `keep` accepts, sorted.

    `keep` also applies to the unchanged entries, e.g. completed ones age out.
    """
    merged = [entry for entry in entries if entry.get("uuid") not in changed]
    merged += changed.values()
    return sorted(filter(keep, merged), key=sort_order)
