"""Shared fixtures."""

import datetime as dt

import pytest

TODAY = dt.date(2026, 11, 10)


def _pub(pid: str, *rows: tuple[str, str]) -> dict:
    return {"publicationId": pid, "publications": [{"applicableFor": d, "value": v} for d, v in rows]}


@pytest.fixture
def sample() -> list[dict]:
    """Canned National Gas response around gas day 10 Nov 2026."""
    return [
        _pub("PUBOBJ330", ("2026-11-09", "11000000000"), ("2026-11-10", "10400000000")),
        _pub("PUBOB2050", ("2026-11-10", "55.06")),
        _pub("PUBOB2046", ("2026-11-10", "")),
        _pub("PUBOB637", ("2026-11-09", "290"), ("2026-11-10", "1.2")),  # 290 x 10.97 = 3181.3 GWh; 1.2 is partial
        _pub("PUBOB2535", ("2026-11-09", "250"), ("2026-11-10", "245"), ("2026-11-11", "240")),
        _pub("PUBOB2066", ("2026-11-09", "300")),
        _pub("PUBOB690", ("2026-11-11", "260")),  # made 10 Nov for 11 Nov
        _pub("PUBOB36", ("2026-11-11", "999"), ("2026-11-12", "270")),  # older forecast for 11 Nov is ignored
        _pub("PUBOBJ507", ("2026-11-10", "6.2")),
        _pub("PUBOBJ510", ("2026-11-10", "7.8")),
        _pub("PUBOBJ635", ("2026-11-09", "264.5")),
        _pub("PUBOBJ627", ("2026-11-09", "188.3")),
        _pub("PUBOBJ570", ("2026-11-09", "73.8")),
        _pub("PUBOBJ629", ("2026-11-09", "59.9")),
        _pub("PUBOBJ630", ("2026-11-09", "16.3")),
        _pub("PUBOBJ628", ("2026-11-09", "0")),
    ]
