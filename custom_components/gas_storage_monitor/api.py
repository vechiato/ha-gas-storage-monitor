"""National Gas operational data: fetch + parse. No Home Assistant imports, so it runs standalone."""

import datetime as dt

import aiohttp

URL = "https://api.nationalgas.com/operationaldata/v1/publications/gasday"
# National Gas returns 403 to non-browser User-Agents.
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) HomeAssistant-gas_storage_monitor/0.1",
}
IDS = {
    "PUBOBJ330": "stock_kwh",  # Storage, Daily Aggregated Stock level, D+1
    "PUBOB2050": "medium_pct",  # Medium Storage, Actual Stock %
    "PUBOB2046": "long_pct",  # Long Storage (Rough), Actual Stock %
    # Volume, not the energy item PUBOBJ1030: that one leaves out part of demand (its ratio to
    # this swings 6-10 kWh/m3 through the year), while forecasts and seasonal normals are volume.
    "PUBOB637": "demand_mscm",  # Demand Actual, NTS, D+1
    "PUBOB2535": "normal_mscm",  # Demand, NTS, Seasonal Normal Demand
    "PUBOB2066": "cold_mscm",  # Demand - Cold (seasonal)
    "PUBOB2067": "warm_mscm",  # Demand - Warm (seasonal)
    "PUBOB690": "fc1",  # Demand Forecast, NTS, made 1..7 days ahead of the gas day
    "PUBOB36": "fc2",
    "PUBOB39": "fc3",
    "PUBOB42": "fc4",
    "PUBOB45": "fc5",
    "PUBOBJ2341": "fc6",
    "PUBOBJ2342": "fc7",
    "PUBOBJ507": "temp_c",  # Temperature, Forecast, D
    "PUBOBJ510": "temp_normal_c",  # Temperature, Seasonal Normal, D
    # Physical input to the NTS by source, D+1. Subterminal = all beach terminals, Langeled included.
    "PUBOBJ635": "in_total_mscm",  # NTS System Input Physical
    "PUBOBJ627": "in_beach_mscm",  # Aggregate Physical Volume, Subterminal
    # Easington-Langeled. Norway's other pipe, Vesterled, is metered with UK gas at St Fergus.
    "PUBOBJ570": "in_norway_mscm",
    "PUBOBJ629": "in_lng_mscm",  # Aggregate Physical Volume, LNG Importation
    "PUBOBJ630": "in_storage_mscm",  # Aggregate Physical Volume, Storage Withdrawal
    "PUBOBJ628": "in_ic_mscm",  # Aggregate Physical Volume, Interconnector (imports only)
}
LEADS = range(1, 8)
# fixed GB calorific value, ~39.5 MJ/m3 = 10.97 GWh per mscm; real CV moves ~1%.
# National Gas publishes daily CV if this ever needs to be exact.
GWH_PER_MSCM = 10.97
# Daily NTS volumes peak around 450 mscm. National Gas has published provisional figures 1,000,000
# mscm too high (gas day 2026-12-10); dropping them leaves the sensor on the last good day until fixed.
MAX_MSCM = 1000
DAY = dt.timedelta(days=1)


async def fetch(session, today, days=5, ahead=8):
    """Raw publications from `days` before `today` (UK date) to `ahead` days after. Feed to parse() or history()."""
    body = {
        "publicationIds": list(IDS),
        "fromDate": str(today - dt.timedelta(days=days)),
        "toDate": str(today + dt.timedelta(days=ahead)),
    }
    async with session.post(URL, json=body, headers=HEADERS, timeout=aiohttp.ClientTimeout(total=30)) as resp:
        resp.raise_for_status()
        return await resp.json()


def _series(raw):
    """Raw series per IDS key: {key: {date: value}}."""
    s: dict[str, dict[dt.date, float]] = {key: {} for key in IDS.values()}
    for item in raw:
        if not (key := IDS.get(item.get("publicationId"))):
            continue
        for p in item.get("publications") or []:
            if p.get("value") in (None, ""):
                continue
            v = float(p["value"])
            if v > MAX_MSCM and (key.endswith("_mscm") or key.startswith("fc")):
                continue
            s[key][dt.date.fromisoformat(p["applicableFor"])] = v
    return s


def _gwh(series):
    return {d: round(v * GWH_PER_MSCM, 1) for d, v in series.items()}


def history(raw):
    """Per-gas-day series for each sensor key: {key: {date: value}}."""
    s = _series(raw)
    # National Gas sometimes posts a partial demand figure in the morning (e.g. 1.2 mscm at 10:20,
    # the real ~270 at 12:20). Skip anything below 30% of the seasonal normal until it's complete.
    demand = _gwh({d: v for d, v in s["demand_mscm"].items() if v >= 0.3 * s["normal_mscm"].get(d, 0)})
    stock = s["stock_kwh"]

    def cover_ahead(d):
        # Forecasts made on day d for the next 7 gas days.
        fc = [s[f"fc{k}"][d + k * DAY] for k in LEADS if d + k * DAY in s[f"fc{k}"]]
        return round(stock[d] / 1e6 / (sum(fc) / len(fc) * GWH_PER_MSCM), 2) if fc else None

    return {
        "stock_gwh": {d: round(v / 1e6, 1) for d, v in stock.items()},
        "medium_pct": s["medium_pct"],
        "long_pct": s["long_pct"],
        "demand_gwh": demand,
        "days": {d: round(v / 1e6 / demand[d - DAY], 2) for d, v in stock.items() if demand.get(d - DAY)},
        # stock / average forecast demand of the next 7 days, not a day-by-day drawdown
        "days_forecast": {d: v for d in stock if (v := cover_ahead(d)) is not None},
        # Negative = net withdrawal from storage.
        "stock_change_gwh": {d: round((v - stock[d - DAY]) / 1e6, 1) for d, v in stock.items() if d - DAY in stock},
        "normal_gwh": _gwh(s["normal_mscm"]),
        "cold_gwh": _gwh(s["cold_mscm"]),
        "warm_gwh": _gwh(s["warm_mscm"]),
        "temp_c": s["temp_c"],
        "temp_normal_c": s["temp_normal_c"],
        "temp_delta": {
            d: round(t - s["temp_normal_c"][d], 1) for d, t in s["temp_c"].items() if d in s["temp_normal_c"]
        },
        "supply_total_gwh": _gwh(s["in_total_mscm"]),
        # Beach terminals minus Langeled; Norwegian gas landing at St Fergus stays in here.
        "supply_beach_gwh": _gwh(
            {d: v - s["in_norway_mscm"][d] for d, v in s["in_beach_mscm"].items() if d in s["in_norway_mscm"]}
        ),
        "supply_norway_gwh": _gwh(s["in_norway_mscm"]),
        "supply_lng_gwh": _gwh(s["in_lng_mscm"]),
        "supply_storage_gwh": _gwh(s["in_storage_mscm"]),
        "supply_ic_gwh": _gwh(s["in_ic_mscm"]),
    }


def forecast(raw, today):
    """Next 7 gas days: newest available demand forecast for each, with seasonal normal."""
    s = _series(raw)
    rows = []
    for k in LEADS:
        d = today + k * DAY
        # Shortest lead time = most recent forecast for that day.
        v = next((s[f"fc{j}"][d] for j in LEADS if d in s[f"fc{j}"]), None)
        if v is not None:
            normal = s["normal_mscm"].get(d)
            rows.append(
                {
                    "date": d.isoformat(),
                    "demand_gwh": round(v * GWH_PER_MSCM),
                    "normal_gwh": round(normal * GWH_PER_MSCM) if normal is not None else None,
                }
            )
    return rows


def parse(raw, today):
    """Latest value per sensor key up to `today` (UK date), plus `<key>_date` for the gas day it applies to."""
    h = history(raw)
    out = {}
    for key, series in h.items():
        if past := [d for d in series if d <= today]:
            out[key], out[f"{key}_date"] = series[max(past)], max(past)
    # Seasonal demand is compared with actual demand, so it uses the same (previous) gas day.
    for key in ("normal_gwh", "cold_gwh", "warm_gwh"):
        out.pop(key, None), out.pop(f"{key}_date", None)
        if (v := h[key].get(out.get("demand_gwh_date"))) is not None:
            out[key], out[f"{key}_date"] = v, out["demand_gwh_date"]
    if rows := forecast(raw, today):
        out["forecast"] = rows
        out["forecast_gwh"], out["forecast_gwh_date"] = rows[0]["demand_gwh"], dt.date.fromisoformat(rows[0]["date"])
    out["stock_date"] = out.get("stock_gwh_date")  # the "Gas day" sensor
    return out
