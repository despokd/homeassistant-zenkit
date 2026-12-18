"""The Zenkit api."""

import asyncio
import datetime
import email.utils
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import (
    DUE_DATETIME_FORMAT,
    DUE_DATE_FORMAT,
    ENTRIES_LIMIT,
    REQUEST_TIMEOUT,
    RETRY_DELAYS,
    SYNC_LIMIT,
    ZENKIT_URL,
)
from .elements import (
    assignees_element,
    due_element,
    labels_element,
    notes_element,
    open_entries_filter,
    option_by_name,
    option_names,
    recently_completed_filter,
    stage_element,
    status_option,
    title_element,
)
from .exceptions import (
    CannotConnectException,
    CannotLoginException,
    InvalidValueException,
    RateLimitedException,
    UpdateFailedException,
)

_LOGGER = logging.getLogger(__name__)

SUPPORTED_FIELDS = {
    "name",
    "completed",
    "description",
    "due",
    "status",
    "labels",
    "assignees",
}


@dataclass
class _Response:
    """A response with its body read, so it outlives the connection."""

    status: int
    text: str
    retry_after: str | None = None

    def json(self) -> Any:
        """Parse the body, raises ValueError if it is not JSON."""
        return json.loads(self.text)


def _log_error(response: _Response, message: str, *args) -> None:
    """Log a failed response, its body may not be JSON (e.g. a proxy error page)."""
    _LOGGER.error(
        message + ": HTTP %s: %s",
        *args,
        response.status,
        response.text[:500],
    )


def user_image_url(user: dict, size: int, url: str = ZENKIT_URL) -> str | None:
    """Get the URL of a user's profile image, it needs no API key."""
    if not user.get("isImagePreferred") or not user.get("imageLink"):
        return None
    return f"{url}/api/v1/files/{user['imageLink']}/convert?w={size}&h={size}"


def _retry_after_seconds(value: str | None) -> float | None:
    """Seconds of a `Retry-After` header (delay or HTTP date), None if missing."""
    if not value:
        return None
    try:
        return max(float(value), 0)
    except ValueError:
        pass
    try:
        date = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if date.tzinfo is None:
        date = date.replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    return max((date - now).total_seconds(), 0)


def _is_retryable(response: _Response) -> bool:
    """Whether a failed request may succeed when sent again."""
    return response.status == 429 or response.status >= 500


def _entry_fields(
    elements: list[dict],
    list_short_id: str,
    users: list[dict] | None = None,
    **kwargs,
) -> dict:
    """Get the entry fields to write the given values.

    `users` are the members of the list, needed to write assignees.
    """
    unsupported = set(kwargs) - SUPPORTED_FIELDS
    if unsupported:
        raise NotImplementedError(
            "Update of fields not implemented: %s" % ", ".join(sorted(unsupported))
        )

    def require(element: dict | None, name: str) -> str:
        if element is None:
            raise UpdateFailedException(
                "List %s has no %s field" % (list_short_id, name)
            )
        return element["uuid"]

    fields = {}
    if "name" in kwargs:
        fields[f"{require(title_element(elements), 'title')}_text"] = kwargs["name"]
    if "description" in kwargs:
        # null clears the text, Zenkit then returns ""
        uuid = require(notes_element(elements), "description")
        fields[f"{uuid}_text"] = kwargs["description"] or None
    if "due" in kwargs:
        uuid = require(due_element(elements), "due date")
        fields.update(_due_fields(uuid, kwargs["due"]))
    if "completed" in kwargs:
        stage = stage_element(elements)
        if stage is None:
            raise UpdateFailedException(
                "List %s has no status field to complete items" % list_short_id
            )
        option = status_option(stage, kwargs["completed"])
        if option is None and kwargs["completed"]:
            raise UpdateFailedException(
                "List %s has no done status option" % list_short_id
            )
        # Only `_categories` is writable, `_categories_sort` is ignored by Zenkit
        fields[f"{stage['uuid']}_categories"] = [option["id"]] if option else []
    if "status" in kwargs:
        stage = _require_field(stage_element(elements), "status")
        fields[f"{stage['uuid']}_categories"] = [_option_id(stage, kwargs["status"])]
    if "labels" in kwargs:
        labels = _require_field(labels_element(elements), "labels")
        fields[f"{labels['uuid']}_categories"] = [
            _option_id(labels, name) for name in kwargs["labels"]
        ]
    if "assignees" in kwargs:
        assignees = _require_field(assignees_element(elements), "assignees")
        fields[f"{assignees['uuid']}_persons"] = [
            _user_id(users or [], name) for name in kwargs["assignees"]
        ]
    return fields


def _checklist(name: str, items: list[str]) -> dict:
    """Get a new checklist with unchecked items, Zenkit requires its uuid."""
    return {
        "uuid": str(uuid.uuid4()),
        "name": name,
        "items": [{"text": text, "checked": False} for text in items],
        "shouldCheckedItemsBeHidden": False,
    }


def _require_field(element: dict | None, field: str) -> dict:
    """Fail with a message for the user if a list lacks a field."""
    if element is None:
        raise InvalidValueException("missing_field", field=field)
    return element


def _option_id(element: dict, name: str) -> int:
    """Get the id of an option of a categories element by its name."""
    option = option_by_name(element, name)
    if option is None:
        raise InvalidValueException(
            "unknown_option",
            field=element.get("name") or "",
            value=name,
            options=", ".join(option_names(element)) or "-",
        )
    return option["id"]


def _user_id(users: list[dict], name: str) -> int:
    """Get the id of a list member by their display name, username or id."""
    wanted = name.strip().casefold()
    for user in users:
        names = (user.get("displayname"), user.get("fullname"), user.get("username"))
        if wanted == str(user.get("id")) or wanted in (
            (n or "").strip().casefold() for n in names
        ):
            return user["id"]
    raise InvalidValueException(
        "unknown_user",
        value=name,
        users=", ".join(user.get("displayname") or "" for user in users) or "-",
    )


def _due_fields(uuid: str, due: datetime.date | None) -> dict:
    """Get the date element fields for a due date, date-time or none."""
    if isinstance(due, datetime.datetime):
        value = due.astimezone(datetime.timezone.utc).strftime(DUE_DATETIME_FORMAT)
        return {f"{uuid}_date": value, f"{uuid}_hasTime": True}
    # An empty string is rejected, null clears the date
    value = due.strftime(DUE_DATE_FORMAT) if due is not None else None
    return {f"{uuid}_date": value, f"{uuid}_hasTime": False}


def _folder(workspace: dict, workspaces: list[dict]) -> dict:
    """Get the top-level workspace and folder path of the lists in a workspace."""
    # Folders are nested workspaces, top-level ones are of type "folder" too,
    # so only `parentWorkspaceId` tells them apart (docs/zenkit/workspaces.md)
    by_id = {w["id"]: w for w in workspaces}
    path = [workspace]
    while (
        parent := by_id.get(path[0].get("parentWorkspaceId"))
    ) and parent not in path:
        path.insert(0, parent)
    folders = path[1:]
    return {
        "workspace": path[0]["name"],
        "folder": folders[-1]["name"] if folders else None,
        "folder_id": folders[-1]["id"] if folders else None,
        "folder_path": [folder["name"] for folder in folders],
    }


class Zenkit:
    """Class to manage fetching Zenkit data with API key authentication."""

    def __init__(
        self, session: aiohttp.ClientSession, api_key: str, url: str = ZENKIT_URL
    ) -> None:
        """Initialize with HA's shared web session, the API key and the host."""
        # https://base.zenkit.com/docs/api/overview/introduction
        self._session = session
        self.url = url
        self.api_url = f"{url}/api/v1"
        self.api_key = api_key
        self.headers = {
            "Content-Type": "application/json",
            "Zenkit-API-Key": self.api_key,
        }
        self.elements: dict[str, list[dict]] = {}

    async def _request(
        self,
        method: str,
        url: str,
        json: Any = None,
        params: dict | None = None,
    ) -> _Response:
        """Send a request, raises aiohttp.ClientError or TimeoutError."""
        async with self._session.request(
            method,
            url,
            headers=self.headers,
            json=json,
            params=params,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as response:
            return _Response(
                response.status,
                await response.text(),
                response.headers.get("Retry-After"),
            )

    async def login(self) -> dict:
        """Login to the Zenkit API, returns the current user."""
        # https://base.zenkit.com/docs/api/overview/authentication
        url = f"{self.api_url}/auth/currentuser"
        try:
            response = await self._request("GET", url)
        except (aiohttp.ClientError, TimeoutError) as error:
            raise CannotConnectException from error

        if response.status == 401:
            raise CannotLoginException
        if response.status != 200:
            _log_error(response, "Failed to login")
            raise CannotConnectException
        try:
            user = response.json()
        except ValueError as error:
            raise CannotConnectException from error
        if type(user) is not dict or user.get("username") is None:
            raise CannotLoginException

        return user

    async def get_organization(self, organization_id: int) -> dict | None:
        """Get an organization of the current user, None if it is not one of them."""
        # Not in the docs, /organizations/{id} is no endpoint
        url = f"{self.api_url}/users/me/organizations"
        response = await self._request("GET", url)
        if response.status != 200:
            _log_error(response, "Failed to fetch organizations")
            raise UpdateFailedException("Failed to fetch organizations")

        return next(
            (
                organization
                for organization in response.json()["organizations"]
                if organization["id"] == organization_id
            ),
            None,
        )

    async def get_organization_members_count(self, organization_id: int) -> int:
        """Get the number of users of an organization."""
        # Not in the docs, also returns the users with their emails
        url = f"{self.api_url}/organizations/{organization_id}/users"
        response = await self._request("GET", url)
        if response.status != 200:
            _log_error(response, "Failed to fetch organization users")
            raise UpdateFailedException("Failed to fetch organization users")

        return response.json()["filteredTotal"]

    async def get_unread_notifications_count(self) -> int:
        """Get the number of new notifications."""
        # https://base.zenkit.com/docs/api/notifications/get-api-v1-users-me-notifications
        url = f"{self.api_url}/users/me/notifications"
        response = await self._request("GET", url, params={"limit": 1})
        if response.status != 200:
            _log_error(response, "Failed to fetch notifications")
            raise UpdateFailedException("Failed to fetch notifications")

        return response.json()["newNotificationsCount"]

    async def get_lists(self) -> dict:
        """Get lists."""
        # https://base.zenkit.com/docs/api/workspaces/get-api-v1-users-me-workspaceswithlists
        url = f"{self.api_url}/users/me/workspacesWithLists"
        try:
            response = await self._request("GET", url)
        except (aiohttp.ClientError, TimeoutError) as error:
            raise CannotConnectException("Failed to fetch lists: %s" % error) from error
        if response.status == 401:
            raise CannotLoginException
        workspaces = response.json()
        if not workspaces:
            # Zenkit answers 200 [] instead of 401 to a rejected key, which would
            # remove all lists; login raises CannotLoginException for such a key
            await self.login()
        lists = []
        for workspace in workspaces:
            folder = _folder(workspace, workspaces)
            for list in workspace["lists"]:
                lists.append({**list, "_folder": folder})
        return lists

    async def get_list_entries(self, list_short_id: str) -> list[dict]:
        """Get the open list entries, page by page.

        Completed entries are left out by Zenkit once the list's fields are cached,
        else all entries are returned.
        """
        filter = open_entries_filter(self.elements.get(list_short_id))
        entries = []
        while True:
            page = await self._get_list_entries_page(
                list_short_id, len(entries), filter
            )
            if page["listEntries"] is None:
                return entries
            entries += page["listEntries"]
            # Stop on an empty page too, in case the total changes while paging
            if not page["listEntries"] or page["countData"]["filteredTotal"] <= len(
                entries
            ):
                return entries

    async def get_completed_entries(
        self, list_short_id: str, since: datetime.datetime
    ) -> list[dict]:
        """Get the entries completed (last changed) since a time, one page at most.

        Empty without a request while the list's fields are unknown or it has no
        done status, so completed entries are never fetched unfiltered.
        """
        filter = recently_completed_filter(self.elements.get(list_short_id), since)
        if filter is None:
            return []
        page = await self._get_list_entries_page(list_short_id, 0, filter)
        entries = page["listEntries"] or []
        if page["countData"]["filteredTotal"] > len(entries):
            _LOGGER.debug(
                "List %s has %s recently completed entries, showing %s",
                list_short_id,
                page["countData"]["filteredTotal"],
                len(entries),
            )
        return entries

    async def sync_entries(
        self, list_short_id: str, watermark: dict
    ) -> tuple[list[dict], dict]:
        """Get the entries changed after a watermark, and the watermark to continue.

        `watermark` is `{"id", "updated_at"}`: the `nextWatermark` of an earlier
        sync, or `{"id": 0, "updated_at": <ISO time>}` to start at a time. Returns
        open, completed and deleted (`deprecated_at`) entries alike, with all
        fields; batches are fetched until one isn't full. Without changes the
        entries are empty and the watermark is the one given. See
        docs/zenkit/api-overview.md#watermark-sync.
        """
        # https://base.zenkit.com/docs/api/entries/post-api-v1-lists-listshortid-entries-sync
        url = f"{self.api_url}/lists/{list_short_id}/entries/sync"
        entries: list[dict] = []
        while True:
            batch = await self._post_entries(
                url,
                {"watermark": watermark, "limit": SYNC_LIMIT},
                "Failed to sync entries of list %s" % list_short_id,
            )
            changed = batch.get("listEntries") or []
            entries += changed
            next_watermark = batch.get("nextWatermark") or watermark
            # Stop on a watermark that doesn't move too, so paging always ends
            if len(changed) < SYNC_LIMIT or next_watermark == watermark:
                return entries, next_watermark
            watermark = next_watermark

    async def _get_list_entries_page(
        self, list_short_id: str, skip: int, filter: dict
    ) -> dict:
        """Get one page of list entries, retrying transient errors."""
        # https://base.zenkit.com/docs/api/entries/post-api-v1-lists-listshortid-entries-filter-list
        url = f"{self.api_url}/lists/{list_short_id}/entries/filter/list"
        data = {
            "filter": filter,
            "groupByElementId": 0,
            "limit": ENTRIES_LIMIT,
            "skip": skip,
            "exclude": [],
            "allowDeprecated": False,
            "taskStyle": False,
        }
        return await self._post_entries(
            url,
            data,
            "Failed to fetch entries of list %s at %s" % (list_short_id, skip),
        )

    async def _post_entries(self, url: str, data: dict, message: str) -> dict:
        """Post a request for entries, retrying transient errors.

        `message` names the request in logs and exceptions.
        """
        for delay in (*RETRY_DELAYS, None):
            response = None
            unreachable = False
            try:
                response = await self._request("POST", url, json=data)
            except (aiohttp.ClientError, TimeoutError) as error:
                # Logged by the coordinator if the last attempt fails too
                _LOGGER.debug("%s: %s", message, error)
                unreachable = True
                retry = True
            else:
                if response.status == 401:
                    # The API key was revoked, the coordinator starts a reauth
                    raise CannotLoginException
                if response.status == 200:
                    try:
                        return response.json()
                    except ValueError:
                        pass
                _log_error(response, "%s", message)
                retry = response.status == 200 or _is_retryable(response)
            if delay is None or not retry:
                break
            await asyncio.sleep(delay)

        if response is not None and response.status == 429:
            # The coordinator defers the next poll, see docs/zenkit/api-overview.md
            raise RateLimitedException(
                message, _retry_after_seconds(response.retry_after)
            )
        if unreachable:
            # The coordinator logs an unreachable Zenkit at info level
            raise CannotConnectException(message)
        raise UpdateFailedException(message)

    async def get_list_entry(self, list_any_id: str, entry_id: str) -> dict:
        """Get list entry."""
        # https://base.zenkit.com/docs/api/entries/get-api-v1-lists-listallid-entries-listentryallid
        url = f"{self.api_url}/lists/{list_any_id}/entries/{entry_id}"
        response = await self._request("GET", url)
        if response.status != 200:
            _log_error(response, "Failed to fetch entry %s", entry_id)
            raise UpdateFailedException("Failed to fetch entry %s" % entry_id)

        return response.json()

    async def create_entry(
        self,
        list_short_id: str,
        entry_id: str,
        checklist: dict | None = None,
        **kwargs,
    ) -> None:
        """Add an entry with its fields to a list.

        `checklist` is `{"name": ..., "items": [text, ...]}`, its items unchecked.
        """
        # https://base.zenkit.com/docs/api/entries/post-api-v1-lists-listid-entries
        url = f"{self.api_url}/lists/{list_short_id}/entries"
        data = {
            "uuid": entry_id,
            **await self._write_fields(list_short_id, **kwargs),
        }
        if checklist is not None:
            # Not an element, written with the entry, see docs/zenkit/zenkit-todo.md
            data["checklists"] = [_checklist(checklist["name"], checklist["items"])]
        response = await self._request("POST", url, json=data)

        if response.status != 200:
            _log_error(response, "Failed to create entry in list %s", list_short_id)
            raise Exception("Error creating list entry")

    async def update_entry(self, list_short_id: str, entry_id: str, **kwargs) -> None:
        """Update an entry in a list."""
        if not kwargs:
            return None

        update = await self._write_fields(list_short_id, **kwargs)

        # https://base.zenkit.com/docs/api/entries/put-api-v1-lists-listid-entries-listentryid
        url = f"{self.api_url}/lists/{list_short_id}/entries/{entry_id}"
        response = await self._request("PUT", url, json=update)

        if response.status != 200:
            _log_error(response, "Failed to update entry %s", entry_id)
            raise Exception("Error updating list entry")

    async def reorder_entry(
        self, list_short_id: str, entry_id: str, previous_id: int | None
    ) -> None:
        """Move an entry right after the entry with the numeric id `previous_id`.

        `None` moves it to the top. Zenkit only changes the moved entry's
        `sortOrder`, see docs/zenkit/zenkit-todo.md#entry-order.
        """
        # https://base.zenkit.com/docs/api/entries/put-api-v1-lists-listallid-entries-listentryid-reorder
        url = f"{self.api_url}/lists/{list_short_id}/entries/{entry_id}/reorder"
        response = await self._request("PUT", url, json={"beforeAnchorId": previous_id})

        if response.status != 200:
            _log_error(response, "Failed to move entry %s", entry_id)
            raise Exception("Error moving list entry")

    async def _write_fields(self, list_short_id: str, **kwargs) -> dict:
        """Get the entry fields to write the given values to a list."""
        # Fetched on each write, so renamed or added fields and options are picked up
        elements = await self.get_list_elements(list_short_id)
        users = None
        if kwargs.get("assignees"):
            users = await self.get_list_users(list_short_id)
        return _entry_fields(elements, list_short_id, users, **kwargs)

    async def get_list_users(self, list_any_id: str) -> list[dict]:
        """Get the members of a list, they can be assigned to its entries."""
        # Not in the docs, see docs/zenkit/zenkit-todo.md#writing-entries
        url = f"{self.api_url}/lists/{list_any_id}/users"
        response = await self._request("GET", url)
        if response.status != 200:
            _log_error(response, "Failed to fetch users of list %s", list_any_id)
            raise UpdateFailedException(
                "Failed to fetch users of list %s" % list_any_id
            )
        return response.json()

    async def get_list_elements(self, list_any_id: str) -> list[dict]:
        """Get the elements (fields) of a list."""
        # https://base.zenkit.com/docs/api/elements/get-api-v1-lists-listallid-elements
        url = f"{self.api_url}/lists/{list_any_id}/elements"
        response = await self._request("GET", url)
        if response.status != 200:
            _log_error(response, "Failed to fetch fields of list %s", list_any_id)
            raise UpdateFailedException(
                "Failed to fetch fields of list %s" % list_any_id
            )

        # Cached for reading entries, refreshed on each write
        self.elements[list_any_id] = response.json()
        return self.elements[list_any_id]

    async def deprecate_entries(self, list_id: str, entriesIds: list[str]) -> None:
        # https://base.zenkit.com/docs/api/entries/post-api-v1-lists-listid-entries-delete-filter
        url = f"{self.api_url}/lists/{list_id}/entries/delete/filter"
        listEntryIds = []

        for id in entriesIds:
            try:
                entry = await self.get_list_entry(list_id, id)
            except Exception as error:
                _LOGGER.error("Failed to fetch list entry: %s", id)
                continue
            listEntryIds.append(entry["id"])

        data = {
            "listEntryIds": listEntryIds,
        }
        response = await self._request("POST", url, json=data)

        if response.status != 200:
            _log_error(response, "Failed to delete entries in list %s", list_id)
            raise Exception("Error deleting list entries %s" % entriesIds)
