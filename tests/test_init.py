"""Config flow, setup and unload against a test Home Assistant."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gas_storage_monitor import BACKFILL, DOMAIN, api

from .conftest import TODAY


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: None, enable_custom_integrations: None) -> None:
    """Recorder (a manifest dependency) and custom_components/ in every test.

    recorder_mock has to be requested before anything that sets up hass.
    """


@pytest.fixture
def mock_fetch(sample: list[dict]) -> Generator[AsyncMock]:
    """Serve the canned response, pinned to the same gas day as the sample."""
    real_parse = api.parse
    with (
        patch("custom_components.gas_storage_monitor.api.fetch", AsyncMock(return_value=sample)) as fetch,
        patch("custom_components.gas_storage_monitor.api.parse", lambda raw: real_parse(raw, TODAY)),
    ):
        yield fetch


async def test_user_flow(hass: HomeAssistant, mock_fetch: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"history_days": "90"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"history_days": "90"}


async def test_setup_and_unload(hass: HomeAssistant, mock_fetch: AsyncMock) -> None:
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
