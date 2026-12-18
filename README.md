# UK Gas Storage Monitor

The UK's national gas storage, demand and supply by source, in Home Assistant. It tracks the country's gas network, not gas in your home: for your own gas use, see Home Assistant's Energy dashboard.

Data comes from the [National Gas operational data API](https://apideveloper.nationalgas.com/s). You don't need an API key. Built for HA Container. It adds no pip packages and makes no Supervisor calls.

![Gas Storage dashboard](https://raw.githubusercontent.com/vechiato/ha-gas-storage-monitor/main/docs/images/dashboard.png)

## Sensors

All sensors belong to one device, **Gas Storage Monitor**. They're listed here in the order the device page shows them (alphabetical).

The entity IDs below are what you get when the device has no area. Home Assistant builds new entity IDs from area + device + entity name, so if you assign an area during setup (the "Name and assign" step), it adds the area in front: with an area called *Shaft*, `sensor.gas_storage_monitor_stock` becomes `sensor.shaft_gas_storage_monitor_stock`. The dashboard works either way. To avoid the prefix, leave **Area** empty in that step; assigning an area later from the device settings doesn't change the entity IDs. You can also rename the entities afterwards, or remove *Area* under **Settings → System → Entity ID format** before installing (that setting affects every new entity in Home Assistant).

1. **Days of cover** · `sensor.gas_storage_monitor_days_of_cover` · days
   How long the gas in storage would last if storage alone had to meet demand at yesterday's level: *Stock ÷ Demand previous day*. In reality storage only supplies part of UK gas (the rest comes from the North Sea, Norway and LNG imports), so read it as a stress indicator, not as "days until gas runs out".

2. **Days of cover forecast** · `sensor.gas_storage_monitor_days_of_cover_forecast` · days
   The same idea, looking ahead: *Stock ÷ the average forecast demand for the next 7 days*. Lower than Days of cover means demand is expected to rise.

3. **Demand cold** · `sensor.gas_storage_monitor_demand_cold` · GWh
   The demand National Gas plans for on a cold day at this time of year. The upper band on the demand chart.

4. **Demand forecast** · `sensor.gas_storage_monitor_demand_forecast` · GWh
   National Gas's forecast of total demand for tomorrow's gas day. The `forecast` attribute holds the next 7 days (date, forecast demand and seasonal normal), which feeds the dashboard's "Next 7 days" table.

5. **Demand normal** · `sensor.gas_storage_monitor_demand_normal` · GWh
   Seasonal normal demand: what demand would typically be on this date in average weather. Same gas day as Demand previous day, so the two compare directly.

6. **Demand previous day** · `sensor.gas_storage_monitor_demand_previous_day` · GWh
   Actual total demand on the national gas network for the previous gas day: homes and businesses (through the local distribution networks), power stations, large industry and exports. National Gas publishes it the day after.

7. **Demand warm** · `sensor.gas_storage_monitor_demand_warm` · GWh
   The demand expected on a warm day at this time of year. The lower band on the demand chart.

8. **Gas day** · `sensor.gas_storage_monitor_gas_day` · date
   The gas day the storage figures (Stock, Percent full, Stock change) refer to.

9. **Percent full** · `sensor.gas_storage_monitor_percent_full` · %
   How full the medium-range storage sites are: the salt caverns and similar sites that fill and empty several times a year. This is the main measure of UK storage.

10. **Rough percent full** · `sensor.gas_storage_monitor_rough_percent_full` · %
    How full Rough is, the UK's only long-range (seasonal) storage site under the North Sea. It has been close to empty for years, so the dashboard only shows it when it holds gas.

11. **Stock** · `sensor.gas_storage_monitor_stock` · GWh
    Total gas in storage across all sites, as energy.

12. **Stock change** · `sensor.gas_storage_monitor_stock_change` · GWh
    Today's stock minus yesterday's. Negative means gas was taken out of storage (normal in winter); positive means gas was put in.

13. **Supply beach terminals** · `sensor.gas_storage_monitor_supply_beach_terminals` · GWh
    Gas from the beach terminals, where offshore pipelines come ashore (St Fergus, Bacton, Easington, Teesside, Barrow and others), minus Langeled. Mostly UK North Sea production, but it also includes the Norwegian gas that lands at St Fergus through Vesterled and the Tampen Link, which is metered together with UK gas and can't be split out. That is a large amount, roughly 70 TWh in 2025, so this is not a UK-only figure. National Gas's beach-terminal figure also includes Langeled, which is subtracted here and shown under Supply Norway (Langeled). Called *Supply UK beach* in v0.1.3 and *Supply UK North Sea* in v0.1.4 to v0.1.7; installs from those versions keep the entity ID `…_supply_uk_beach` or `…_supply_uk_north_sea`.

14. **Supply interconnectors** · `sensor.gas_storage_monitor_supply_interconnectors` · GWh
    Gas imported through the pipelines from Belgium (IUK), the Netherlands (BBL) and Ireland (Moffat). Close to zero most of the year, because the UK usually exports through them; it picks up in cold spells.

15. **Supply LNG** · `sensor.gas_storage_monitor_supply_lng` · GWh
    Gas from the LNG import terminals: South Hook and Dragon at Milford Haven, and Isle of Grain.

16. **Supply Norway (Langeled)** · `sensor.gas_storage_monitor_supply_norway_langeled` · GWh
    Gas through Langeled, Norway's main pipeline to the UK (lands at Easington). It is the part of Norway's supply that can be measured on its own, so read it as a floor: the Norwegian gas arriving at St Fergus counts under Supply beach terminals. Over 2025 Langeled carried about 250 TWh, against 322 TWh imported from Norway in total (DESNZ). Installs from before v0.1.8 keep the entity ID `…_supply_norway`.

17. **Supply storage** · `sensor.gas_storage_monitor_supply_storage` · GWh
    Gas taken out of storage and put into the network. This is gross withdrawal; Stock change is net of injection.

18. **Supply total** · `sensor.gas_storage_monitor_supply_total` · GWh
    All gas put into the national network that day. The other Supply sensors add up to this.

19. **Temperature vs normal** · `sensor.gas_storage_monitor_temperature_vs_normal` · °C
    National Gas's temperature forecast for today minus the seasonal normal temperature. Negative means colder than usual, which pushes demand up. Attributes `forecast_c` and `normal_c` hold the two temperatures.

Most sensors also have a `gas_day` attribute: the gas day that figure belongs to. The Supply sensors are for the previous gas day, like Demand previous day.

### Terms

- **Gas day:** the gas industry's day, 05:00 to 05:00 UK time.
- **National gas network (NTS):** the high-pressure National Transmission System run by National Gas.
- **GWh:** gigawatt-hours of energy. 1 GWh = 1 million kWh, roughly a year of gas for 80 typical UK homes.
- **mscm:** million standard cubic metres, the unit National Gas uses for demand volumes.

### Where the data comes from

| Sensor | National Gas data item | Published |
|---|---|---|
| Stock | PUBOBJ330 | daily, about 15:30, for the same gas day |
| Percent full / Rough percent full | PUBOB2050 / PUBOB2046 | daily, about 15:30 |
| Demand previous day | PUBOB637 | about 14:00 the next day |
| Demand forecast | PUBOB690, PUBOB36, PUBOB39, PUBOB42, PUBOB45, PUBOBJ2341, PUBOBJ2342 (forecasts made 1 to 7 days ahead) | daily, about 16:00 |
| Demand normal / cold / warm | PUBOB2535 / PUBOB2066 / PUBOB2067 | published for the year ahead |
| Temperature vs normal | PUBOBJ507, PUBOBJ510 | daily |
| Supply total / beach terminals / Norway (Langeled) / LNG / storage / interconnectors | PUBOBJ635 / PUBOBJ627 minus PUBOBJ570 / PUBOBJ570 / PUBOBJ629 / PUBOBJ630 / PUBOBJ628 | about 14:00 the next day |

All demand and supply figures use National Gas's volume data (mscm), converted at a fixed 10.97 GWh per mscm, so demand, supply and their forecasts compare like with like. The energy item PUBOBJ1030 is not used: it leaves out part of demand (likely exports and storage injection), so its ratio to volume swings from 6 to 10 through the year.

National Gas sometimes posts an incomplete demand figure for the previous day in the morning and replaces it a couple of hours later. Figures below 30 % of the seasonal normal are ignored until then.

The integration polls every hour. On first setup it also imports past days into long-term statistics (90 by default, see [History](#history-optional)), so the charts start out full.

## Dashboard

The integration adds a **UK Gas Storage** dashboard to the sidebar (`/gas-storage`). It's built from `dashboard.yaml` using built-in cards only, so it's read-only in the UI and updates along with the integration. To customise it, copy that YAML into a dashboard of your own.

### Reading the dashboard

Left column, top to bottom:

| On screen | Sensor | How to read it |
|---|---|---|
| Line at the top | | What the page covers and when it updates |
| Date badge next to "UK storage" | Gas day | Which gas day the storage figures are for |
| **Full** gauge | Percent full | Red below 25 %, amber below 50 %, green above |
| **Days of cover** gauge | Days of cover | Red below 4 days, amber below 7, green above |
| **Stock** tile | Stock | |
| **Change** tile | Stock change | Negative = gas withdrawn since yesterday |
| **Demand** tile | Demand previous day | |
| **Cover ahead** tile | Days of cover forecast | |
| **Tomorrow** tile | Demand forecast | |
| **vs normal temp** tile | Temperature vs normal | Negative = colder than usual |
| **Rough** tile | Rough percent full | Only shown when Rough holds gas |
| **Total** badge next to "Supply yesterday" | Supply total | All gas put into the network on the previous gas day |
| **Beach**, **Langeled**, **LNG**, **Storage** tiles | Supply sensors | Where that gas came from (Beach is Supply beach terminals; Langeled is Supply Norway (Langeled)) |
| **Interconnectors** tile | Supply interconnectors | Only shown when gas is coming in through them |
| Supply share table | Supply sensors | Each source's share of the day's supply. Beach terminals and Norway (Langeled) are close to flat all winter; LNG and storage cover the rise on cold days |
| **Next 7 days** table | Demand forecast (`forecast` attribute) | Forecast demand per gas day next to the seasonal normal; a big gap above normal means a cold spell is expected |
| Weather card | your weather entity | Only shown if you chose one (see below) |
| **Days of cover** chart | Days of cover, Days of cover forecast | Blue uses yesterday's demand, yellow uses forecast demand; a falling line means storage is being used up faster than demand eases |

Right column, **Last 90 days** (up to 180 with a longer [history](#history-optional)):

| Chart | Sensor | How to read it |
|---|---|---|
| **% full** | Percent full | Storage usually fills through summer and autumn and drains through winter |
| **Daily change (GWh)** | Stock change | Bars above zero are injection, below zero are withdrawal |
| **Demand (GWh)** | Demand previous day, normal, cold, warm | Blue is actual demand; yellow is normal; red and green are the cold and warm bands. Blue near red means a cold-weather level of demand |
| **Supply by source (GWh)** | Supply beach terminals, Norway (Langeled), LNG, storage, interconnectors | Lines rising together with demand show which source is meeting it; in winter that is mostly LNG and storage |
| **Temperature vs normal (°C)** | Temperature vs normal | Bars below zero are colder-than-normal days; they usually line up with demand rising towards the cold band |

The charts show daily averages from Home Assistant's long-term statistics. A gap means National Gas published no data for those days (for example, the seasonal normal temperature is missing for 1 to 7 October 2026).

It works on phones too:

<img src="https://raw.githubusercontent.com/vechiato/ha-gas-storage-monitor/main/docs/images/dashboard-phone.png" alt="Gas Storage dashboard on a phone" width="320">

### Weather forecast (optional)

During setup, or later under **Configure**, you can choose a weather entity you already have (Pirate Weather, Met Office, Met.no, …). Its daily forecast is then shown on the dashboard next to the demand forecast. Clear the field to hide it.

<img src="https://raw.githubusercontent.com/vechiato/ha-gas-storage-monitor/main/docs/images/setup.png" alt="Configure dialog with the weather forecast and history options" width="480">

### History (optional)

**History to import** sets how far back the integration loads past days: 90 days (default), 6 months, 1 year or 2 years. You can raise it later under **Configure**; the older days load in the background, which takes a few minutes for a year or more because National Gas limits how much you can request at once. Lowering it doesn't delete anything.

The dashboard charts follow it up to 180 days, since daily charts get hard to read beyond that. The full history is in the **History** panel.

## Install

Requires Home Assistant 2025.11 or newer.

**Marketplace** (Settings → Marketplace):

1. Search for **UK Gas Storage Monitor**. If it doesn't show up, select **Add from link** and paste `https://github.com/vechiato/ha-gas-storage-monitor`.
2. If asked, connect GitHub. This happens once, only on installs that never had HACS, and only reads public data.
3. Open **UK Gas Storage Monitor**, select **Install**, then **Set up**.
4. In the **Name and assign** step, leave **Area** empty if you want entity IDs without an area prefix (see [Sensors](#sensors)). You can assign an area later from the device settings without changing the entity IDs.

**HACS** (Home Assistant without the Marketplace): search for **UK Gas Storage Monitor** in HACS, install it, restart Home Assistant, then add **UK Gas Storage Monitor** under Settings → Devices & services.

**Manual:** copy `custom_components/gas_storage_monitor/` into your `config/custom_components/` folder, restart Home Assistant, then add **UK Gas Storage Monitor** under Settings → Devices & services.

## Updating

Install the new version from the Marketplace or HACS, then restart Home Assistant. A restart is needed because Home Assistant only loads an integration's code when it starts.

If you rename the integration's entities, or Home Assistant renames them (for example adding the area name when you choose an area during setup), the dashboard follows: reload the integration under Settings → Devices & services → UK Gas Storage Monitor → ⋮ → Reload.

## Tests and linting

```sh
uv sync                       # dev tools: pytest + HA test harness, mypy, pre-commit
uv run pre-commit install     # ruff, mypy, codespell, gitleaks etc. on every commit
uv run pytest                 # parser tests plus config flow and setup against a test HA
uv run pre-commit run --all-files
```

CI runs the same checks on every push.

## Releasing

Bump `version` in `custom_components/gas_storage_monitor/manifest.json` and push to main. The Release workflow then publishes a GitHub release for that version, with the integration zipped as an asset. HACS installs that zip, so its download count is the number of installs and updates.

The release notes are the body of the version-bump commit (everything after its first line), and HACS shows them as the changelog. Write them for users: what changed, whether sensors, entity IDs or the dashboard change, and "Restart Home Assistant after updating." Make the bump the last commit in the push, because the workflow reads only the newest one. When releasing through a pull request, the notes come from the merge commit's message, so with squash-and-merge put them in the PR description. A bump commit with no body gets GitHub's list of merged pull requests instead.

## Development lab

Throwaway HA in Podman. The integration folder is mounted read-only, so restart the container after you change the code.

```sh
mkdir -p lab/config
podman run -d --name hass-lab -p 8123:8123 -e TZ=Europe/London \
  -v "$PWD/lab/config:/config" \
  -v "$PWD/custom_components/gas_storage_monitor:/config/custom_components/gas_storage_monitor:ro" \
  ghcr.io/home-assistant/home-assistant:stable
podman exec -i -e PW=<password> hass-lab python3 - < lab/smoke.py   # onboard, add integration, check sensors + dashboard
podman restart hass-lab                                            # after code changes
```
