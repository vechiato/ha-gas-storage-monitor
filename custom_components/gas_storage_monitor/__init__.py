"""Gas Storage Monitor: national gas storage levels and days of cover."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import logging
from pathlib import Path
import re

from homeassistant.components import frontend
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceConfig
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics, statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.json import json_bytes, json_fragment
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util, slugify
from homeassistant.util.yaml import load_yaml_dict

from . import api

DOMAIN = "gas_storage_monitor"
PLATFORMS = [Platform.SENSOR]
DASHBOARD_URL = "gas-storage"
_LOGGER = logging.getLogger(__name__)

BACKFILL_DAYS = 90  # default, and what every install got before the history option existed
HISTORY_DAYS = (90, 180, 365, 730)
# National Gas rejects much more than ~120 days of all our items in one request (error 2005,
# "data volume threshold") and blocks bursts with 429, so longer backfills go in spaced chunks.
CHUNK_DAYS = 100
CHUNK_PAUSE = 30
# key: (unit, recorder unit_class, days after the gas day the value became visible)
# Stock/% publish ~15:30 on the gas day; demand D+1 publishes ~14:00 the next day.
BACKFILL = {
    "stock_gwh": ("GWh", "energy", 0),
    "medium_pct": ("%", "unitless", 0),
    "long_pct": ("%", "unitless", 0),
    "demand_gwh": ("GWh", "energy", 1),
    "days": ("d", "duration", 0),
    "stock_change_gwh": ("GWh", "energy", 0),
    "days_forecast": ("d", "duration", 0),
    # Seasonal demand lines up with actual demand on the chart, so it shares its 1-day shift.
    "normal_gwh": ("GWh", "energy", 1),
    "cold_gwh": ("GWh", "energy", 1),
    "warm_gwh": ("GWh", "energy", 1),
    "temp_delta": ("°C", "temperature", 0),
    # Supply by source publishes D+1, like demand.
    **{f"supply_{k}_gwh": ("GWh", "energy", 1) for k in ("total", "beach", "norway", "lng", "storage", "ic")},
}

# National Gas published gas day 2026-12-10's supply 1,000,000 mscm too high (api.MAX_MSCM now drops
# such values). Installs that recorded it before then get those hours set to the last good value.
SPIKE_FROM = datetime(2026, 12, 9, tzinfo=UTC)  # a day early, so the first rows are good
SPIKE_KEYS = ("supply_total_gwh", "supply_beach_gwh")
SPIKE_LIMIT = api.MAX_MSCM * api.GWH_PER_MSCM


def _history_days(entry: ConfigEntry) -> int:
    return int(entry.options.get("history_days", BACKFILL_DAYS))


def _pending_backfill(entry: ConfigEntry) -> bool:
    """Sensors added in later versions get their history, and a longer history option gets the older days."""
    return any(key not in entry.data.get("backfilled", []) for key in BACKFILL) or _history_days(
        entry
    ) > entry.data.get("backfilled_days", BACKFILL_DAYS)


def _uk_today(uk: tzinfo | None) -> date:
    """Today in the UK. Gas days are UK dates, whatever timezone HA or its host runs in."""
    return dt_util.now(uk).date()


async def _fetch_history(session, days: int, today: date) -> list:
    raw = []
    for i, back in enumerate(range(days, 0, -CHUNK_DAYS)):
        if i:
            await asyncio.sleep(CHUNK_PAUSE)
        # chunks overlap by a day, which history() needs for day-on-day values; the last one adds forecasts
        raw += await api.fetch(session, today, days=back, ahead=CHUNK_DAYS - back if back > CHUNK_DAYS else 8)
    return raw


async def _backfill(hass: HomeAssistant, entry: ConfigEntry, session) -> None:
    """Import past gas days into long-term statistics. New sensors get the whole window; sensors
    already backfilled only get the days before their old window, so recorded stats aren't touched."""
    done = entry.data.get("backfilled", [])
    have = entry.data.get("backfilled_days", BACKFILL_DAYS)
    want = max(_history_days(entry), have)
    todo = [key for key in BACKFILL if key not in done or want > have]
    uk = await dt_util.async_get_time_zone("Europe/London")
    # one date for the whole run: a long backfill pauses between chunks and can cross midnight
    today = _uk_today(uk)
    hist = api.history(await _fetch_history(session, want, today))
    reg = er.async_get(hass)
    now_hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    # first gas day of the old window or later; everything from there on is already in the recorder
    old_start = today - timedelta(days=have)
    for key in todo:
        unit, unit_class, shift = BACKFILL[key]
        if not (entity_id := reg.async_get_entity_id("sensor", DOMAIN, f"{DOMAIN}_{key}")):
            continue
        # one hourly row per gas day at 16:00 UK; daily graphs only need one point.
        stats: list[StatisticData] = [
            {"start": start, "mean": v, "min": v, "max": v}
            for d, v in sorted(hist[key].items())
            if (start := datetime.combine(d + timedelta(days=shift), time(16), uk)) < now_hour
            and (key not in done or d < old_start)
        ]
        async_import_statistics(
            hass,
            {
                "source": "recorder",
                "statistic_id": entity_id,
                "name": None,
                "unit_of_measurement": unit,
                "unit_class": unit_class,
                "mean_type": StatisticMeanType.ARITHMETIC,
                "has_sum": False,
            },
            stats,
        )
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "backfilled": [*done, *(k for k in todo if k not in done)],
            "backfilled_days": want,
        },
    )
    _LOGGER.info("Backfilled %s days of statistics for %s", want, ", ".join(todo))


def _spike_fixes(rows: list) -> list[StatisticData]:
    """Hourly rows over SPIKE_LIMIT, rewritten to the mean of the last good row before them."""
    fixes: list[StatisticData] = []
    good = None
    for row in rows:
        if (row.get("max") or 0) <= SPIKE_LIMIT:
            good = row["mean"]
        elif good is not None:
            start = dt_util.utc_from_timestamp(row["start"])
            fixes.append({"start": start, "mean": good, "min": good, "max": good})
    return fixes


async def _repair_spikes(hass: HomeAssistant) -> None:
    reg = er.async_get(hass)
    ids = {
        entity_id: key
        for key in SPIKE_KEYS
        if (entity_id := reg.async_get_entity_id("sensor", DOMAIN, f"{DOMAIN}_{key}"))
    }
    if not ids:
        return
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, SPIKE_FROM, None, set(ids), "hour", None, {"mean", "min", "max"}
    )
    for entity_id, rows in stats.items():
        if not (fixes := _spike_fixes(rows)):
            continue
        unit, unit_class, _ = BACKFILL[ids[entity_id]]
        async_import_statistics(
            hass,
            {
                "source": "recorder",
                "statistic_id": entity_id,
                "name": None,
                "unit_of_measurement": unit,
                "unit_class": unit_class,
                "mean_type": StatisticMeanType.ARITHMETIC,
                "has_sum": False,
            },
            fixes,
        )
        _LOGGER.info("Repaired %s hours of %s recorded from a bad National Gas figure", len(fixes), entity_id)


async def _repair_spikes_safe(hass: HomeAssistant) -> None:
    try:
        await _repair_spikes(hass)
    except Exception:  # cosmetic; retried on next setup
        _LOGGER.exception("Could not repair gas supply statistics")


class _Dashboard(LovelaceConfig):
    """Read-only dashboard built from dashboard.yaml at setup (reload the integration to refresh)."""

    mode = "yaml"

    def __init__(self, hass: HomeAssistant, config: dict) -> None:
        super().__init__(hass, DASHBOARD_URL, {"mode": "yaml"})
        self._config, self._json = config, json_fragment(json_bytes(config))

    async def async_get_info(self) -> dict:
        return {"mode": self.mode, "views": len(self._config["views"])}

    async def async_load(self, force: bool) -> dict:
        return self._config

    async def async_json(self, force: bool) -> json_fragment:
        return self._json


_DEFAULT_ID = re.compile(rf"sensor\.{DOMAIN}_[a-z0-9_]+")


def _entity_ids(hass: HomeAssistant) -> dict[str, str]:
    """Default entity ID -> the entity ID this install actually has, for every sensor that differs."""
    from .sensor import SENSORS  # noqa: PLC0415 - sensor imports DOMAIN from here

    reg = er.async_get(hass)
    ids = {}
    for desc in SENSORS:
        default = f"sensor.{DOMAIN}_{slugify(str(desc.name))}"
        if (actual := reg.async_get_entity_id("sensor", DOMAIN, f"{DOMAIN}_{desc.key}")) and actual != default:
            ids[default] = actual
    return ids


def _rewrite(node, ids: dict[str, str]):
    """Swap default entity IDs for the real ones anywhere in the config, templates included."""
    if isinstance(node, dict):
        return {k: _rewrite(v, ids) for k, v in node.items()}
    if isinstance(node, list):
        return [_rewrite(v, ids) for v in node]
    if isinstance(node, str):
        return _DEFAULT_ID.sub(lambda m: ids.get(m.group(0), m.group(0)), node)
    return node


def _set_days(node, days: int) -> None:
    """Charts and their heading cover the history option instead of dashboard.yaml's 90 days."""
    if isinstance(node, list):
        for v in node:
            _set_days(v, days)
    elif isinstance(node, dict):
        if "days_to_show" in node:
            node["days_to_show"] = days
        if node.get("heading") == f"Last {BACKFILL_DAYS} days":
            node["heading"] = f"Last {days} days"
        for v in node.values():
            _set_days(v, days)


def _load_dashboard(weather: str | None, ids: dict[str, str], days: int = BACKFILL_DAYS) -> dict:
    """dashboard.yaml with this install's entity IDs, charts covering `days`, and `if_weather`
    cards pointed at the chosen weather entity or dropped."""
    config = load_yaml_dict(Path(__file__).parent / "dashboard.yaml")
    for section in config["views"][0]["sections"]:
        cards = []
        for card in section["cards"]:
            if card.pop("if_weather", False):
                if not weather:
                    continue
                if "entity" in card:
                    card["entity"] = weather
            cards.append(card)
        section["cards"] = cards
    # daily charts get unreadable past ~6 months; longer history is for the History panel
    _set_days(config, min(days, 180))
    return _rewrite(config, ids)


async def _register_dashboard(hass: HomeAssistant, weather: str | None, days: int) -> None:
    # mirrors how lovelace registers its own dashboards; LOVELACE_DATA and LovelaceConfig
    # are internal API, so if a HA update breaks this, only the dashboard is lost.
    # Entity IDs are read at setup: reload the integration after renaming entities.
    config = await hass.async_add_executor_job(_load_dashboard, weather, _entity_ids(hass), days)
    hass.data[LOVELACE_DATA].dashboards[DASHBOARD_URL] = _Dashboard(hass, config)
    frontend.async_register_built_in_panel(
        hass,
        "lovelace",
        frontend_url_path=DASHBOARD_URL,
        sidebar_title="UK Gas Storage",
        sidebar_icon="mdi:storage-tank",
        require_admin=False,
        config={"mode": "yaml"},
    )


def _remove_dashboard(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, DASHBOARD_URL, warn_if_unknown=False)
    if data := hass.data.get(LOVELACE_DATA):
        data.dashboards.pop(DASHBOARD_URL, None)


async def _update(session, uk: tzinfo | None) -> dict:
    today = _uk_today(uk)
    return api.parse(await api.fetch(session, today), today)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    uk = await dt_util.async_get_time_zone("Europe/London")
    entry.runtime_data = coordinator = DataUpdateCoordinator(
        hass,
        logging.getLogger(__name__),
        config_entry=entry,
        name=DOMAIN,
        update_method=lambda: _update(session, uk),
        # data lands once a day ~15:30; hourly polling = one small POST/h, picks it up within the hour
        update_interval=timedelta(hours=1),
    )
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    try:
        await _register_dashboard(hass, entry.options.get("weather"), _history_days(entry))
    except Exception:  # sensors must keep working if HA internals change
        _LOGGER.exception("Could not register Gas Storage dashboard")
    if _pending_backfill(entry):
        entry.async_create_background_task(hass, _backfill_safe(hass, entry, session), "gas_storage_backfill")

    @callback
    def _repair(_now=None) -> None:
        entry.async_create_background_task(hass, _repair_spikes_safe(hass), "gas_storage_repair")

    _repair()
    # The hour HA restarted in is compiled later from states that can still hold the spike.
    entry.async_on_unload(async_call_later(hass, timedelta(hours=2), _repair))
    return True


async def _backfill_safe(hass, entry, session):
    try:
        await _backfill(hass, entry, session)
    except Exception:  # history is a nice-to-have; retried on next setup
        _LOGGER.exception("Could not backfill gas storage history")


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    _remove_dashboard(hass)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
