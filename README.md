# Fuel Stop Planner

**Programming for Data Science — Final Project · New College of Florida · Gustavo Penna (individual)**

A Streamlit web app that answers three questions a driver usually settles on gut feeling:

1. **Where should I stop?** Every gas station along the route is ranked by what it really saves
   once the detour is paid for, in fuel and in the driver's time. The cheapest sign is often not
   the best stop.
2. **Do I need to stop at all, and how much should I buy?** From the fuel already in the tank,
   the app says which stations are reachable before the reserve and how many gallons to buy.
3. **Should I fill up now or wait a week?** A crude-oil model, tested week by week on 20 years of
   data, gives a "wait" / "fill up now" verdict with its own track record.

An AI assistant explains every answer; every number it writes is checked against the app's
calculation. Not financial advice: historical data and arithmetic only.

- **Live app:** https://fuel-stop-planner-xrdyeu8bcgcles5drprxeb.streamlit.app (a demo trip with
  made-up stations and the saved EIA prices; no account or key needed)
- **Project report:** [`docs/report/project-report.md`](docs/report/project-report.md)
- **Slides:** [`docs/slides/fuel-stop-planner-slides.pdf`](docs/slides/fuel-stop-planner-slides.pdf)
- **Screenshots:** [`docs/screenshots/`](docs/screenshots/)

![Where to stop](docs/screenshots/01-where-to-stop.jpg)

## Pages

| Page | What it shows |
|---|---|
| Where to stop | The recommended station, what it saves, the cheapest station and why it is (or is not) the best, a map, all stations, and how the saving is calculated |
| When to fill up | The wait / fill-up verdict, its track record, and the evidence: Florida vs U.S. prices, crude-oil → pump correlation by lag, average change by month, and a rolling-origin comparison of forecasts |
| Sensitivity | How many extra miles a price gap is worth, for each value of time |
| EDA | Data quality, descriptive statistics, outlier detection and treatment, correlation analysis (lead-lag, Florida − U.S. gap, price levels), key insights |
| How to use | A short manual and a glossary |

## Data sources

Every API returns **JSON** over HTTPS. Retrieval and parsing live in `fuelstop/providers/` (one module per
API, no UI code); `fuelstop/services.py` chooses between them with `PROVIDER`.

| Need | Source | Endpoint | Key | What is read |
|---|---|---|---|---|
| Weekly regular gasoline, Florida and U.S. | EIA Open Data API v2 | `GET /v2/petroleum/pri/gnd/data/` | free key | `response.data[]` with `period` and `value` |
| Weekly WTI crude oil, $/bbl | EIA Open Data API v2 | `GET /v2/seriesid/PET.RWTC.W` | same key | `response.data[]`; the Friday value is aligned to the following Monday |
| Station prices | Google Places API (New) | `POST /v1/places:searchNearby` | server key | `places[]` with `id`, `displayName`, `location`, `fuelOptions.fuelPrices[]` |
| Route and detours | Google Routes API v2 | `POST /directions/v2:computeRoutes` | server key | `routes[0]` with `distanceMeters`, `duration`, `polyline` |
| Map and address search | Google Maps JavaScript API | browser | browser key | rendered in the page |
| Car fuel economy | fueleconomy.gov (EPA/DOE) | `GET /ws/rest/vehicle/...` | none | `city08`, `comb08`, `highway08`, `fuelType` |
| Plain-language text | Groq (OpenAI-compatible), else Anthropic | chat completions / messages | optional | the model's text, with every number checked |

Both Google calls send a **field mask**, so only the fields above are requested and billed, and
call counts are capped in `fuelstop/config.py`.

**Stored data.** `data/eia_weekly.csv` is the weekly EIA series (`period`, `florida`, `us`, `wti`):
public U.S. government data, refreshed when the API answers and used as a fallback when it does
not. Google Places and Routes responses are **never** written to disk (Google's terms allow
storing only place IDs), and the screenshots of the route pages use the synthetic test mode.

## Method in brief

- **Net benefit of a stop:** `gallons × (route price − station price) − detour fuel cost − value of
  time × detour minutes`. The route price is the median of the stations right on the route.
- **Detours are measured, not guessed:** Routes is called on a 10 km stretch of road around each
  station, with and without the station as a waypoint. The most promising stations are measured
  first and the ranking is redone after each, so the recommendation always rests on a measured
  detour; the others use an out-and-back estimate, marked as such.
- **Fuel plan:** reachability before a reserve (15% of the tank, at least 2 gal) and the gallons
  to buy at each station (`fuelplan.py`).
- **Forecast:** OLS per horizon on last week's pump change and the last two weeks of crude-oil
  change, refitted every week on past data only and compared with "next week = this week"
  (rolling-origin evaluation). The edge is small and the app says so.
- **LLM layer:** the model only phrases numbers computed in Python; `llm.validate()` checks every
  number against the facts, retries, then falls back to a deterministic template.

## Run it

Needs **Python 3.11 or newer** (built and tested on 3.12). Versions are pinned in
`requirements.txt`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py            # demo trip, sample stations, no keys needed
.venv/bin/python -m pytest -q             # 424 tests, no network and no keys
```

Without keys the app opens on a demo trip, Sarasota → Orlando, with made-up stations and the
saved EIA prices. The sample was picked to show a case where the cheapest station is not the best
stop; it illustrates the method and is not evidence about real prices. With live data the app
opens empty: choose the route (*Find stations*) and the car. `FUEL_DEMO_TRIP=1` or `0` overrides
either.

**With real data:**

```bash
cp .env.example .env                      # fill in the keys; .env is never committed
PROVIDER=google .venv/bin/streamlit run app.py
.venv/bin/python scripts/day1_check.py    # optional: one live call per API, prints PASS/WARN/FAIL
```

Keys come only from environment variables, a local `.env` or Streamlit secrets; the server key
never reaches the browser. Without a Google key the app falls back to the demo trip.

## Structure

```
app.py               the Streamlit interface (start here)
fuelstop/            the code behind it
├── core/            pure calculations, no network and no interface
│   ├── detour.py        net benefit and break-even miles
│   ├── recommend.py     the answer: go, skip or no stop
│   ├── insight.py       cheapest station vs best station
│   ├── fuelplan.py      reachable stations and gallons to buy
│   ├── driver.py        fuel reserve
│   ├── forecast.py      forecast models, verdict and track record
│   └── geo.py           route polyline and corridor
├── providers/       one module per API (EIA, Places, Routes, fueleconomy.gov) + synthetic data
├── ui/              Google map, map links, address search, browser location
├── services.py      chooses real or synthetic data, measures detours
├── llm.py           assistant, number validator and template fallback
├── config.py        settings and API call caps
└── envfile.py       reads the keys from .env or Streamlit secrets
data/                weekly EIA series (CSV)
docs/                project report, slides and screenshots
scripts/             live check of the APIs
tests/               424 unit and app tests
```

## Privacy and terms

- The browser location is kept only in the session, never logged or stored.
- Station names are treated as untrusted text (escaped before display).
- Places content is shown on a Google map, as Google's terms require.
