"""Parser tests. No Home Assistant needed."""

import datetime as dt

from custom_components.gas_storage_monitor.api import history, parse

from .conftest import TODAY, _pub


def test_parse(sample: list[dict]) -> None:
    r = parse(sample, TODAY)
    assert r["stock_gwh"] == 10400.0
    assert r["stock_date"] == TODAY
    assert r["medium_pct"] == 55.06
    assert "long_pct" not in r
    assert r["demand_gwh"] == 3181.3
    assert r["days"] == round(10400 / 3181.3, 2)
    assert r["stock_change_gwh"] == -600.0
    assert r["days_date"] == TODAY
    assert r["normal_gwh"] == 2742.5
    assert r["normal_gwh_date"] == dt.date(2026, 11, 9)
    assert r["cold_gwh"] == 3291.0
    assert "warm_gwh" not in r
    assert r["forecast"] == [
        {"date": "2026-11-11", "demand_gwh": 2852, "normal_gwh": 2633},
        {"date": "2026-11-12", "demand_gwh": 2962, "normal_gwh": None},
    ]
    assert r["forecast_gwh"] == 2852
    assert r["days_forecast"] == round(10400 / (265 * 10.97), 2)  # mean of 260 and 270 mscm
    assert r["temp_delta"] == -1.6
    assert r["temp_c"] == 6.2
    assert r["supply_beach_gwh"] == round((188.3 - 73.8) * 10.97, 1)
    assert r["supply_norway_gwh"] == 809.6
    assert r["supply_ic_gwh"] == 0
    assert r["supply_total_gwh_date"] == dt.date(2026, 11, 9)


def test_parse_empty() -> None:
    assert parse([], TODAY) == {"stock_date": None}


def test_days_needs_previous_demand(sample: list[dict]) -> None:
    assert list(history(sample)["days"]) == [TODAY]  # 9 Nov stock has no 8 Nov demand


def test_implausible_volume_dropped(sample: list[dict]) -> None:
    # National Gas's provisional NTS input for 2026-12-10 was the real ~273 mscm plus 1,000,000.
    sample.append(_pub("PUBOBJ635", ("2026-11-10", "1000273.13919")))
    r = parse(sample, TODAY)
    assert r["supply_total_gwh"] == round(264.5 * 10.97, 1)
    assert r["supply_total_gwh_date"] == dt.date(2026, 11, 9)
