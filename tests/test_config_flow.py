"""Tests for the Zenkit config flow."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.zenkit.const import (
    CONF_COMPLETED_DAYS,
    CONF_LIST_TYPES,
    CONF_SHOPPING_LIST,
    DOMAIN,
)
from custom_components.zenkit.config_flow import normalize_url
from custom_components.zenkit.exceptions import (
    CannotConnectException,
    CannotLoginException,
)

USER = {"id": 906842, "username": "user"}
LISTS = [
    {"uuid": "b-uuid", "name": "groceries", "resourceType": "list"},
    {"uuid": "a-uuid", "name": "Chores", "resourceType": "list"},
    {"uuid": "p-uuid", "name": "Project", "resourceType": "project"},
]


@pytest.fixture
def login():
    with (
        patch("custom_components.zenkit.config_flow.Zenkit.login") as login,
        patch("custom_components.zenkit.config_flow.Zenkit.get_lists", return_value=[]),
        patch("custom_components.zenkit.async_setup_entry", return_value=True),
    ):
        login.return_value = USER
        yield login


@pytest.fixture
def get_lists(login):
    with patch(
        "custom_components.zenkit.config_flow.Zenkit.get_lists", return_value=LISTS
    ) as get_lists:
        yield get_lists


async def _submit_key(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "key"}
    )


async def _submit(hass, **list_types_input):
    """Submit the key and the list types."""
    result = await _submit_key(hass)
    if result["type"] is not FlowResultType.FORM or result["errors"]:
        return result
    assert result["step_id"] == "list_types"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], list_types_input
    )


async def test_creates_entry_for_account(hass, login):
    result = await _submit(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "user"
    assert result["data"] == {CONF_TOKEN: "key", CONF_URL: "https://app.zenkit.com"}
    assert result["options"] == {CONF_LIST_TYPES: ["project", "database"]}
    assert result["result"].unique_id == "906842"


async def test_setup_chooses_list_types(hass, login):
    result = await _submit(hass, **{CONF_LIST_TYPES: ["database"]})

    assert result["data"] == {CONF_TOKEN: "key", CONF_URL: "https://app.zenkit.com"}
    assert result["options"] == {CONF_LIST_TYPES: ["database"]}


async def test_same_account_aborts(hass, login):
    MockConfigEntry(domain=DOMAIN, unique_id="906842", version=2).add_to_hass(hass)

    result = await _submit(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (CannotLoginException, "invalid_auth"),
        (CannotConnectException, "cannot_connect"),
        (TimeoutError, "cannot_connect"),
        (ValueError, "unknown"),
    ],
)
async def test_errors(hass, login, error, reason):
    login.side_effect = error

    result = await _submit_key(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}


async def test_setup_chooses_shopping_list(hass, get_lists):
    result = await _submit(hass, **{CONF_LIST_TYPES: ["database"]})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "shopping_list"
    field = result["data_schema"].schema[CONF_SHOPPING_LIST]
    # Lists of a type that isn't synced are left out
    assert [option["label"] for option in field.config["options"]] == [
        "Chores",
        "groceries",
    ]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SHOPPING_LIST: "b-uuid"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_TOKEN: "key", CONF_URL: "https://app.zenkit.com"}
    assert result["options"] == {
        CONF_LIST_TYPES: ["database"],
        CONF_SHOPPING_LIST: "b-uuid",
    }


async def test_setup_shopping_list_can_stay_empty(hass, get_lists):
    result = await _submit(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_LIST_TYPES: ["project", "database"]}


async def test_setup_skips_shopping_list_when_lists_fail(hass, get_lists):
    get_lists.side_effect = CannotConnectException

    result = await _submit(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_LIST_TYPES: ["project", "database"]}


async def test_options_choose_shopping_list(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="906842", version=2)
    entry.add_to_hass(hass)
    entry.runtime_data = MagicMock(
        lists=[
            {"uuid": "b-uuid", "name": "groceries"},
            {"uuid": "a-uuid", "name": "Chores"},
        ]
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    field = result["data_schema"].schema[CONF_SHOPPING_LIST]
    assert [option["label"] for option in field.config["options"]] == [
        "Chores",
        "groceries",
    ]

    with patch("custom_components.zenkit.async_setup_entry", return_value=True):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_SHOPPING_LIST: "b-uuid", CONF_LIST_TYPES: ["project"]},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_SHOPPING_LIST: "b-uuid",
        CONF_LIST_TYPES: ["project"],
        CONF_COMPLETED_DAYS: 7,
    }


async def test_options_of_unloaded_entry_have_no_lists(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="906842", version=2)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    field = result["data_schema"].schema[CONF_SHOPPING_LIST]
    assert field.config["options"] == []


async def test_options_list_types_default_to_all(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="906842", version=2)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    with patch("custom_components.zenkit.async_setup_entry", return_value=True):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {}
        )

    assert entry.options == {
        CONF_LIST_TYPES: ["project", "database"],
        CONF_COMPLETED_DAYS: 7,
    }


def _reauth_entry(hass, unique_id="906842"):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id,
        version=2,
        minor_version=2,
        title="user",
        data={CONF_TOKEN: "old"},
    )
    entry.add_to_hass(hass)
    return entry


async def _reauth(hass, entry, token="new"):
    result = await entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: token}
    )


@pytest.mark.parametrize("unique_id", ["906842", None])
async def test_reauth_stores_new_key(hass, login, unique_id):
    entry = _reauth_entry(hass, unique_id)

    result = await _reauth(hass, entry)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {CONF_TOKEN: "new"}


async def test_reauth_with_other_account_aborts(hass, login):
    entry = _reauth_entry(hass)
    login.return_value = {"id": 1, "username": "other"}

    result = await _reauth(hass, entry)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert entry.data == {CONF_TOKEN: "old"}


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (CannotLoginException, "invalid_auth"),
        (CannotConnectException, "cannot_connect"),
        (ValueError, "unknown"),
    ],
)
async def test_reauth_errors(hass, login, error, reason):
    entry = _reauth_entry(hass)
    login.side_effect = error

    result = await _reauth(hass, entry)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}


async def test_options_show_completed_days(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="906842", version=2, options={CONF_COMPLETED_DAYS: 3}
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch("custom_components.zenkit.async_setup_entry", return_value=True):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_COMPLETED_DAYS: 7.0}
        )

    # The number selector returns a float
    assert entry.options[CONF_COMPLETED_DAYS] == 7
    assert type(entry.options[CONF_COMPLETED_DAYS]) is int


@pytest.mark.parametrize(
    ("value", "url"),
    [
        ("https://base.zenkit.com", "https://base.zenkit.com"),
        (" https://zenkit.example.com/ ", "https://zenkit.example.com"),
        ("http://192.168.1.5:8080/api/v1/", "http://192.168.1.5:8080"),
        ("zenkit.example.com", None),
        ("ftp://zenkit.example.com", None),
        ("", None),
    ],
)
def test_normalize_url(value, url):
    assert normalize_url(value) == url


async def test_setup_with_other_host(hass, login):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch("custom_components.zenkit.config_flow.Zenkit") as zenkit:
        zenkit.return_value.login = AsyncMock(return_value=USER)
        zenkit.return_value.get_lists = AsyncMock(return_value=[])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_TOKEN: "key", CONF_URL: "https://zenkit.example.com/api/v1"},
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert zenkit.call_args.args[1:] == ("key", "https://zenkit.example.com")
    assert result["data"] == {
        CONF_TOKEN: "key",
        CONF_URL: "https://zenkit.example.com",
    }


async def test_setup_rejects_invalid_url(hass, login):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "key", CONF_URL: "zenkit.example.com"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_URL: "invalid_url"}
    login.assert_not_called()


async def _reconfigure(hass, entry, url):
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: url}
    )


async def test_reconfigure_changes_host(hass, login):
    entry = _reauth_entry(hass)

    result = await _reconfigure(hass, entry, "https://todo.zenkit.com/")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_TOKEN: "old", CONF_URL: "https://todo.zenkit.com"}


async def test_reconfigure_to_other_account_aborts(hass, login):
    entry = _reauth_entry(hass)
    login.return_value = {"id": 1, "username": "other"}

    result = await _reconfigure(hass, entry, "https://zenkit.example.com")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert entry.data == {CONF_TOKEN: "old"}


@pytest.mark.parametrize(
    ("url", "errors"),
    [
        ("zenkit.example.com", {CONF_URL: "invalid_url"}),
        ("https://zenkit.example.com", {"base": "cannot_connect"}),
    ],
)
async def test_reconfigure_errors(hass, login, url, errors):
    entry = _reauth_entry(hass)
    login.side_effect = CannotConnectException

    result = await _reconfigure(hass, entry, url)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    assert entry.data == {CONF_TOKEN: "old"}


async def _configure_url(hass, entry, url, **options):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_URL: url, **options}
    )


async def test_options_change_host(hass, login):
    entry = _reauth_entry(hass)

    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await _configure_url(hass, entry, "https://todo.zenkit.com/")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data == {CONF_TOKEN: "old", CONF_URL: "https://todo.zenkit.com"}
    assert CONF_URL not in entry.options
    login.assert_awaited_once()
    reload.assert_called_once_with(entry.entry_id)


async def test_options_keep_host_without_login(hass, login):
    entry = _reauth_entry(hass)

    result = await _configure_url(
        hass, entry, "https://app.zenkit.com", **{CONF_COMPLETED_DAYS: 3}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data == {CONF_TOKEN: "old"}
    assert entry.options[CONF_COMPLETED_DAYS] == 3
    login.assert_not_called()


@pytest.mark.parametrize(
    ("url", "user", "side_effect", "errors"),
    [
        ("zenkit.example.com", USER, None, {CONF_URL: "invalid_url"}),
        (
            "https://zenkit.example.com",
            USER,
            CannotConnectException,
            {"base": "cannot_connect"},
        ),
        (
            "https://zenkit.example.com",
            {"id": 1, "username": "other"},
            None,
            {"base": "wrong_account"},
        ),
    ],
)
async def test_options_host_errors(hass, login, url, user, side_effect, errors):
    entry = _reauth_entry(hass)
    login.return_value = user
    login.side_effect = side_effect

    result = await _configure_url(hass, entry, url)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    assert entry.data == {CONF_TOKEN: "old"}
    assert entry.options == {}
