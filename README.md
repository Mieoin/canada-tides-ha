# Canada Tides for Home Assistant

A custom integration for tides and water levels at Canadian stations of the **Canadian Hydrographic
Service** (Fisheries and Oceans Canada): the level a gauge measures now, the predicted level, the
difference between them (surge), and the next high and low tides.

It works for the ~1,100 places in the Canadian tide tables and for the ~130 gauges that report every
minute: on the coasts, the St. Lawrence, and the Great Lakes and rivers (water level only there).

Not affiliated with or endorsed by Fisheries and Oceans Canada. **Not to be used for navigation.**

## What you get

One device per station, with the sensors the station has data for:

| Sensor | Unit | Stations | Notes |
|---|---|---|---|
| Water level | m | gauges | the latest reading (within the last hour); attribute `observed_at` |
| Predicted water level | m | tidal | the tide table's level for the current minute |
| Surge | m | gauges with predictions | observed minus predicted: wind and air pressure pushing the water up (+) or down (−) |
| Tide | rising / falling | tidal | attribute `extremes`: highs and lows from half a day ago to a week ahead (`time`, `height`, `type`) |
| Next high tide | timestamp | tidal | |
| Next high tide height | m | tidal | |
| Next low tide | timestamp | tidal | |
| Next low tide height | m | tidal | |

Heights are metres above **chart datum**, the same reference as the tide tables (about the lowest
normal tide); on the Great Lakes and rivers, above that station's datum. Each station's datums are on
its page at [tides.gc.ca](https://www.tides.gc.ca) (the device's *Visit* link).

Gauge stations that stop reporting make their water level and surge sensors unavailable until they
report again; the predictions keep working. If the service is down, the highs and lows already fetched
(a week ahead) keep the tide sensors going.

## Installation

**Marketplace** (built into Home Assistant 2026.11 and later; HACS on older versions): **Settings →
Marketplace**, search for *Canada Tides*, install it, and restart Home Assistant. If your Marketplace
doesn't list it yet, add this repository by its link (type *Integration*) and install it from there.

**By hand:** copy `custom_components/canada_tides` into your Home Assistant `config/custom_components/`
folder and restart.

Then **Settings → Devices & services → Add integration → Canada Tides**. The list shows the 25
stations nearest to your home location with their distance and what they provide; the nearest gauge
that reported in the last hour is preselected. For a station further away, type its 5-digit code
(find it on [tides.gc.ca](https://www.tides.gc.ca)). Add more stations the same way.

Requires Home Assistant 2026.10 or newer.

## How it works

- Data comes from the CHS [Integrated Water Level System API](https://api-iwls.dfo-mpo.gc.ca/swagger-ui/index.html)
  (public, no account or key).
- Every **5 minutes**: the gauge's readings for the last hour and the predictions around now (one or
  two requests). Every **6 hours**: the highs and lows from 13 hours ago to a week ahead.
- CHS allows 3 requests per second and 30 per minute from one address; the integration spaces its
  requests (all stations share one queue) and stays far below that.

## Examples

A notification when a big tide and a surge come together (flooding risk on low-lying shores):

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.my_station_surge
    above: 0.3
conditions:
  - condition: numeric_state
    entity_id: sensor.my_station_next_high_tide_height
    above: 4.5
actions:
  - action: notify.notify
    data:
      message: >
        Surge {{ states('sensor.my_station_surge') }} m; next high tide
        {{ states('sensor.my_station_next_high_tide_height') }} m at
        {{ as_timestamp(states('sensor.my_station_next_high_tide')) | timestamp_custom('%H:%M') }}.
```

Observed against predicted on a dashboard: a history graph card with the *Water level* and *Predicted
water level* sensors. The `extremes` attribute of the *Tide* sensor feeds chart cards that draw tide
curves.

## Privacy

Your home location is never sent anywhere: the integration downloads CHS's station list and measures
the distances in Home Assistant. Requests go only to `api-iwls.dfo-mpo.gc.ca`.

## Data licence

The data belongs to the Canadian Hydrographic Service and is used under its
[licence agreement](https://www.tides.gc.ca/en/licence-agreement), which you accept by using the data:
among other terms, not for navigation and not for commercial derivative products. This product is not
to be used for navigation. It contains intellectual property (Data) of the Canadian Hydrographic
Service of the Department of Fisheries and Oceans. Predictions reflect the information CHS had when
they were requested, and observed conditions may change.

The integration doesn't include any CHS data: it fetches it for you at run time. The test fixtures use
made-up stations and values.

## Development

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r requirements-dev.txt
git config core.hooksPath .githooks          # pre-push: lint + tests at 100% coverage
.venv/bin/ruff check custom_components tests
.venv/bin/mypy custom_components/canada_tides
.venv/bin/pytest tests/ --cov=custom_components/canada_tides
```

## License

The code is [MIT](LICENSE) licensed. The icon (`assets/icon.svg`) is original artwork for this project.
