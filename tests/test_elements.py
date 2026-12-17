"""Tests for the local counterparts of the entries filters."""

import datetime

import pytest

from custom_components.zenkit.elements import (
    is_open_entry,
    is_recently_completed,
    open_entries_filter,
    recently_completed_filter,
)

STAGE = "stage-uuid"
TODO_ID, DONE_ID = 1, 2
SINCE = datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC)


def _stage(options, role="stage"):
    return {
        "id": 7,
        "uuid": STAGE,
        "elementcategory": 6,
        "resourceRole": role,
        "elementData": {"predefinedCategories": options},
    }


TODO = {"id": TODO_ID, "resourceRole": "todo", "colorHex": "#0089d1"}
DONE = {"id": DONE_ID, "resourceRole": "done", "colorHex": "#3ba744"}
UPDATED = {"id": 11, "uuid": "updated", "elementcategory": 9}
ELEMENTS = [_stage([TODO, DONE]), UPDATED]


def _entry(status, updated_at="2026-12-05T10:00:00.000Z", **extra):
    return {
        "uuid": "entry",
        f"{STAGE}_categories": status,
        "updated_at": updated_at,
        **extra,
    }


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (_entry([TODO_ID]), True),
        (_entry([]), True),
        (_entry(None), True),
        ({"uuid": "entry"}, True),
        (_entry([DONE_ID]), False),
        (_entry([TODO_ID], deprecated_at="2026-12-06T10:00:00.000Z"), False),
        (_entry([TODO_ID], deprecated_at=None), True),
    ],
)
def test_is_open_entry(entry, expected):
    assert is_open_entry(entry, ELEMENTS) is expected


@pytest.mark.parametrize(
    "elements",
    [
        None,
        [],
        [_stage([TODO])],
        [{**_stage([TODO, DONE], role=None), "elementcategory": 1}],
    ],
)
def test_is_open_entry_without_done_option(elements):
    # The filter is empty then, the request returns every entry not deleted
    assert open_entries_filter(elements) == {}
    assert is_open_entry(_entry([DONE_ID]), elements)
    assert not is_open_entry(
        _entry([TODO_ID], deprecated_at="2026-12-06T10:00:00.000Z"), elements
    )


def test_is_open_entry_finds_status_by_color():
    elements = [_stage([{**DONE, "resourceRole": None}], role=None)]

    assert open_entries_filter(elements) != {}
    assert not is_open_entry(_entry([DONE_ID]), elements)
    assert is_open_entry(_entry([TODO_ID]), elements)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (_entry([DONE_ID]), True),
        (_entry([DONE_ID], updated_at="2026-12-01T00:00:00.000Z"), True),
        (_entry([DONE_ID], updated_at="2026-12-01T01:00:00+02:00"), False),
        (_entry([DONE_ID], updated_at="2026-11-30T23:59:59.999Z"), False),
        (_entry([DONE_ID], updated_at="2026-12-05T10:00:00"), True),
        (_entry([DONE_ID], updated_at=None), False),
        (_entry([DONE_ID], updated_at="yesterday"), False),
        (_entry([TODO_ID]), False),
        (_entry([DONE_ID], deprecated_at="2026-12-06T10:00:00.000Z"), False),
    ],
)
def test_is_recently_completed(entry, expected):
    assert is_recently_completed(entry, ELEMENTS, SINCE) is expected


@pytest.mark.parametrize(
    "elements", [None, [_stage([TODO]), UPDATED], [_stage([TODO, DONE])]]
)
def test_is_recently_completed_without_filter(elements):
    # Never fetched as completed without the filter, so never shown as such
    assert recently_completed_filter(elements, SINCE) is None
    assert not is_recently_completed(_entry([DONE_ID]), elements, SINCE)
