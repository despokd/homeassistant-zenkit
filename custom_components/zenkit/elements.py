"""Lookup of the elements (fields) of a list, see docs/zenkit/zenkit-todo.md."""

import datetime

from .const import COMPLETED_COLOR, DUE_DATETIME_FORMAT

TEXT_ELEMENT = 1
DATE_ELEMENT = 4
CATEGORIES_ELEMENT = 6
UPDATED_AT_ELEMENT = 9
# dateType of a date filter term between dateFrom and dateTo
ABSOLUTE_DATE_RANGE = 10
HIERARCHY_ELEMENT = 17
SUBENTRIES_ELEMENT = 18
DEPENDENCIES_ELEMENT = 19


def title_element(elements: list[dict]) -> dict | None:
    """Get the title element of a list."""
    return _role_element(elements, "title") or next(
        (element for element in elements if element.get("isPrimary")), None
    )


def notes_element(elements: list[dict]) -> dict | None:
    """Get the description element of a list."""
    return _role_element(elements, "notes") or _unused_element(elements, TEXT_ELEMENT)


def due_element(elements: list[dict]) -> dict | None:
    """Get the due date element of a list."""
    return _role_element(elements, "dueDate") or _unused_element(elements, DATE_ELEMENT)


def stage_element(elements: list[dict]) -> dict | None:
    """Get the status element of a list."""
    stage = _role_element(elements, "stage")
    if stage is not None:
        return stage
    # Fallback for lists without roles: categories element with a "done" colored option
    for element in elements:
        if element.get("elementcategory") == CATEGORIES_ELEMENT and any(
            option.get("colorHex") == COMPLETED_COLOR
            for option in _status_options(element)
        ):
            return element
    return None


def updated_at_element(elements: list[dict]) -> dict | None:
    """Get the Last Updated element of a list, every list has one."""
    return _category_element(elements, UPDATED_AT_ELEMENT)


def labels_element(elements: list[dict]) -> dict | None:
    """Get the labels (tags) element of a list."""
    return _role_element(elements, "tags")


def assignees_element(elements: list[dict]) -> dict | None:
    """Get the assignees element of a list."""
    return _role_element(elements, "assignments")


def option_by_name(element: dict, name: str) -> dict | None:
    """Get the option of a categories element by its name, ignoring case."""
    wanted = name.strip().casefold()
    return next(
        (
            option
            for option in _status_options(element)
            if (option.get("name") or "").strip().casefold() == wanted
        ),
        None,
    )


def option_names(element: dict) -> list[str]:
    """Get the option names of a categories element."""
    return [option.get("name") or "" for option in _status_options(element)]


def subentries_element(elements: list[dict]) -> dict | None:
    """Get the sub-items element of a list."""
    return _role_element(elements, "subtasks") or _category_element(
        elements, SUBENTRIES_ELEMENT
    )


def dependencies_element(elements: list[dict]) -> dict | None:
    """Get the dependencies element of a list."""
    return _role_element(elements, "dependencies") or _category_element(
        elements, DEPENDENCIES_ELEMENT
    )


def hierarchy_element(elements: list[dict]) -> dict | None:
    """Get the hierarchy element of a list."""
    return _category_element(elements, HIERARCHY_ELEMENT)


def status_option(element: dict, completed: bool) -> dict | None:
    """Get the option for the completed or open status of a status element."""
    options = _status_options(element)
    role = "done" if completed else "todo"
    for option in options:
        if option.get("resourceRole") == role:
            return option
    if completed:
        for option in options:
            if option.get("colorHex") == COMPLETED_COLOR:
                return option
    return None


def open_entries_filter(elements: list[dict] | None) -> dict:
    """Get the entries filter which leaves out completed entries.

    Matches the entries without the done option of the status element, see
    docs/zenkit/zenkit-todo.md#filtering-entries. Empty (all entries) while the
    fields are unknown or the list has no status element with a done option.
    """
    stage, done = _done_option(elements)
    if done is None:
        return {}
    return {
        "AND": {
            "TERMS": [
                {
                    "elementId": stage["id"],
                    "modus": "contains",
                    "filterCategories": [done["id"]],
                    "negated": True,
                }
            ]
        }
    }


def recently_completed_filter(
    elements: list[dict] | None, since: datetime.datetime
) -> dict | None:
    """Get the entries filter for completed entries changed since a time.

    Zenkit has no completion time, the Last Updated element stands in for it, see
    docs/zenkit/zenkit-todo.md#date-filters. None while the fields are unknown or
    the list has no status element with a done option or no Last Updated element.
    """
    stage, done = _done_option(elements)
    updated = updated_at_element(elements) if elements else None
    if done is None or updated is None:
        return None
    return {
        "AND": {
            "TERMS": [
                {
                    "elementId": stage["id"],
                    "modus": "contains",
                    "filterCategories": [done["id"]],
                },
                {
                    "elementId": updated["id"],
                    # Ignored for date terms, dateType 10 is the range from dateFrom
                    "modus": "greaterOrEqual",
                    "dateType": ABSOLUTE_DATE_RANGE,
                    "dateFrom": since.astimezone(datetime.UTC).strftime(
                        DUE_DATETIME_FORMAT
                    ),
                },
            ]
        }
    }


def is_open_entry(entry: dict, elements: list[dict] | None) -> bool:
    """Whether the open entries request returns an entry.

    The local counterpart of `open_entries_filter` with `allowDeprecated: False`,
    for entries from `entries/sync`, which takes no filter: not deleted
    (deprecated) and without the done option of the status element. Every entry
    that isn't deleted while that filter is empty.
    """
    if entry.get("deprecated_at"):
        return False
    stage, done = _done_option(elements)
    if done is None:
        return True
    return done["id"] not in (entry.get(f"{stage['uuid']}_categories") or [])


def is_recently_completed(
    entry: dict, elements: list[dict] | None, since: datetime.datetime
) -> bool:
    """Whether the recently completed entries request returns an entry.

    The local counterpart of `recently_completed_filter`: not deleted, with the
    done option, and changed (`updated_at`) since a time. Never while that filter
    is None.
    """
    if entry.get("deprecated_at") or recently_completed_filter(elements, since) is None:
        return False
    if is_open_entry(entry, elements):
        return False
    updated_at = entry_updated_at(entry)
    return updated_at is not None and updated_at >= since


def entry_updated_at(entry: dict) -> datetime.datetime | None:
    """Get when an entry last changed, None if missing or invalid."""
    value = entry.get("updated_at")
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.UTC)


def _done_option(elements: list[dict] | None) -> tuple[dict | None, dict | None]:
    """Get the status element of a list and its done option."""
    stage = stage_element(elements) if elements else None
    done = status_option(stage, True) if stage else None
    return stage, done


def _role_element(elements: list[dict], role: str) -> dict | None:
    """Get the element with a role."""
    for element in elements:
        if element.get("resourceRole") == role:
            return element
    return None


def _category_element(elements: list[dict], category: int) -> dict | None:
    """Get the first element of a category."""
    return next((e for e in elements if e.get("elementcategory") == category), None)


def _unused_element(elements: list[dict], category: int) -> dict | None:
    """Get the first element of a category which is neither the title nor has a role."""
    title = title_element(elements)
    for element in elements:
        if (
            element.get("elementcategory") == category
            and element.get("resourceRole") is None
            and element is not title
        ):
            return element
    return None


def _status_options(element: dict) -> list[dict]:
    """Get the selectable options of a categories element."""
    return (element.get("elementData") or {}).get("predefinedCategories") or []
