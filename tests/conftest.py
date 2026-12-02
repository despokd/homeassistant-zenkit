"""Shared test fixtures."""

import logging

import pytest


@pytest.fixture(autouse=True)
def no_deprecated_device_info_use(caplog):
    """Fail on dict-style use of a DeviceInfo, deprecated since HA 2026.12.

    Home Assistant only logs it for custom integrations (it stops working in
    2027.12), so a test would pass without this check.
    """
    yield
    deprecated = [
        record.getMessage()
        for record in caplog.get_records("call")
        if record.levelno >= logging.WARNING
        and "device infos are dataclasses" in record.getMessage()
    ]
    assert not deprecated, deprecated
