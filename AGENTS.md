# UK Gas Storage Monitor

Home Assistant custom integration for the UK's national gas storage, demand and supply. It follows the national network, not gas in the home. `README.md` describes every sensor and where its data comes from. Read it first.

## Rules

- Never show a figure that is known to be wrong. Implausible or partial National Gas values are dropped, and the sensor keeps the last good gas day.
- No extra pip packages, no Supervisor calls. It must work on HA Container.
- `api.py` has no Home Assistant imports, so it runs and tests on its own.
- Gas days are UK dates. Use the UK date, never the host's or Home Assistant's timezone.
- Existing installs keep their entity IDs. Do not change a sensor's `key`: it is the unique ID. Renaming a sensor changes the entity ID on new installs only.
- The dashboard uses built-in cards only.
- Support the minimum Home Assistant version in `hacs.json` as well as the pinned one. CI tests both.
- Domain: `gas_storage_monitor`. Name: UK Gas Storage Monitor. Device name: Gas Storage Monitor.

## What is here

- `custom_components/gas_storage_monitor/api.py`: fetches the National Gas data and turns it into values. `IDS` maps their data items to our keys.
- `custom_components/gas_storage_monitor/sensor.py`: the sensor list.
- `custom_components/gas_storage_monitor/__init__.py`: setup, history import, repair of badly recorded values, and the dashboard.
- `custom_components/gas_storage_monitor/dashboard.yaml`: the dashboard, written with default entity IDs. They are swapped for the real ones each time it is opened, because choosing an area during setup renames the entities. Reload the integration after editing the file.
- `custom_components/gas_storage_monitor/config_flow.py`: the two options, a weather entity and how much history to import.
- `tests/conftest.py`: a canned National Gas response around 10 November 2026, used by all tests.
- `lab/smoke.py`: sets up the integration in a lab container and prints its sensors. The README has the commands.
- Run tests with `uv run pytest`, and lint with `uv run pre-commit run --all-files`.

## Releasing

A push to `main` that changes the version in `manifest.json` publishes a release. The notes are the body of the newest commit, so make the version bump the last commit and write its body for users. Details are in the README.

## Facts worth knowing

- API: `https://api.nationalgas.com/operationaldata/v1/publications/gasday`. No key, but it returns 403 to user agents that do not look like a browser.
- It rejects more than about 120 days of all our items in one request (error 2005) and answers bursts with 429. Longer history is fetched in 100-day chunks, 30 seconds apart.
- Storage figures come out at about 15:30 for the same gas day. Demand and supply come out at about 14:00 the next day.
- The morning demand figure can be partial. Values under 30% of the seasonal normal are ignored until the full one arrives.
- Gas day 10 December 2026 was published 1,000,000 mscm too high. Volumes over 1,000 mscm are now dropped, and installs that recorded the spike are repaired.
- Volumes are converted at a fixed 10.97 GWh per mscm. Do not use the energy item PUBOBJ1030: it leaves out part of demand.
- Supply beach terminals is the published figure minus Langeled. It still includes Norwegian gas landing at St Fergus, so it is not a UK-only figure.
