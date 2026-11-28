"""Config flow, setup and unload against a test Home Assistant."""

from collections.abc import Generator
import datetime as dt
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gas_storage_monitor import BACKFILL, DOMAIN

from .conftest import TODAY


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: None, enable_custom_integrations: None) -> None:
    """Recorder (a manifest dependency) and custom_components/ in every test.

    recorder_mock has to be requested before anything that sets up hass.
    """


@pytest.fixture
def mock_fetch(sample: list[dict]) -> Generator[AsyncMock]:
    """Serve the canned response."""
    with patch("custom_components.gas_storage_monitor.api.fetch", AsyncMock(return_value=sample)) as fetch:
        yield fetch


async def test_user_flow(hass: HomeAssistant, mock_fetch: AsyncMock, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to("2026-11-10T18:00:00+00:00")  # 18:00 UK on the sample's gas day
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"history_days": "90"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"history_days": "90"}


async def test_setup_and_unload(hass: HomeAssistant, mock_fetch: AsyncMock, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to("2026-11-10T18:00:00+00:00")
    # Mark history as done so setup doesn't start the (slow, chunked) backfill.
    entry = MockConfigEntry(
        domain=DOMAIN, data={"backfilled": list(BACKFILL), "backfilled_days": 90}, options={"history_days": "90"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    stock = hass.states.get("sensor.gas_storage_monitor_stock")
    assert stock is not None
    assert float(stock.state) == 10400.0
    assert stock.attributes["gas_day"] == TODAY.isoformat()
    assert hass.states.get("sensor.gas_storage_monitor_gas_day").state == TODAY.isoformat()

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_uses_uk_date(hass: HomeAssistant, mock_fetch: AsyncMock, freezer: FrozenDateTimeFactory) -> None:
    """00:30 on 11 June in London (BST) is still 10 June in UTC, the usual container timezone.

    The gas day follows London, whatever timezone the host or HA runs in.
    """
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2026-06-10T23:30:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN, data={"backfilled": list(BACKFILL), "backfilled_days": 90}, options={"history_days": "90"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert mock_fetch.await_args.args[1] == dt.date(2026, 6, 11)
