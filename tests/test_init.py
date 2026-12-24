"""Config flow, setup and unload against a test Home Assistant."""

from collections.abc import Generator
import datetime as dt
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics, statistics_during_period
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import json_bytes
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.gas_storage_monitor import BACKFILL, DASHBOARD_URL, DOMAIN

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

    # Choosing an area at the end of setup makes Home Assistant rename the entities.
    dashboard = hass.data[LOVELACE_DATA].dashboards[DASHBOARD_URL]
    assert b"sensor.gas_storage_monitor_stock" in json_bytes(await dashboard.async_json(False))
    reg = er.async_get(hass)
    for old in er.async_entries_for_config_entry(reg, entry.entry_id):
        reg.async_update_entity(old.entity_id, new_entity_id=old.entity_id.replace("sensor.", "sensor.garden_"))
    await hass.async_block_till_done()
    config = json_bytes(await dashboard.async_json(False))
    assert b"sensor.garden_gas_storage_monitor_stock" in config
    assert b"sensor.gas_storage_monitor_" not in config  # cards and templates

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


async def test_repairs_spike(hass: HomeAssistant, mock_fetch: AsyncMock, freezer: FrozenDateTimeFactory) -> None:
    """Hours recorded from the bad 2026-12-10 supply figure are reset to the last good value."""
    freezer.move_to("2026-12-11T18:00:00+00:00")
    entity_id = "sensor.gas_storage_monitor_supply_total"
    hours = [dt.datetime(2026, 12, 11, h, tzinfo=dt.UTC) for h in (10, 11, 12, 13)]
    values = (3009.2, 3009.2, 1.1e7, 1.1e7)
    async_import_statistics(
        hass,
        {
            "source": "recorder",
            "statistic_id": entity_id,
            "name": None,
            "unit_of_measurement": "GWh",
            "unit_class": "energy",
            "mean_type": StatisticMeanType.ARITHMETIC,
            "has_sum": False,
        },
        [{"start": h, "mean": v, "min": v, "max": v} for h, v in zip(hours, values, strict=True)],
    )
    await async_wait_recording_done(hass)
    entry = MockConfigEntry(
        domain=DOMAIN, data={"backfilled": list(BACKFILL), "backfilled_days": 90}, options={"history_days": "90"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, hours[0], None, {entity_id}, "hour", None, {"mean", "max"}
    )
    assert [(r["mean"], r["max"]) for r in stats[entity_id]] == [(3009.2, 3009.2)] * 4
