# Fuel Stop Planner — Project Report

**Programming for Data Science · Final Year-End Project**
Author: Gustavo Penna · Repository: https://github.com/gustavopennagiesb-ncf/fuel-stop-planner

---

## 1. Objective

Drivers face two separate money questions and usually answer both by guessing: **when** to fill
up, and **where**. This project turns both into arithmetic the user can inspect.

The app answers three questions:

1. **Where should I stop on this route?** Not "which station is cheapest", but which one is
   cheapest *after* paying for the detour in fuel and time.
2. **Is this a good week to fill up?** Tested honestly against the naive forecast.
3. **Do I need to stop at all, and how much should I buy?** The driver says how much fuel is in
   the tank; the app works out whether the trip fits, which stations are still reachable, and
   how many gallons are worth buying at each.

A deliberate constraint shaped the whole design: **the language model never produces a number.**
Every figure on screen is computed in Python; the model only phrases what the code already
calculated, and a validator checks it.

## 2. Data sources

Four external APIs, all returning JSON over HTTPS. Retrieval and parsing live in `providers/`,
one module per API, with no UI code.

| Source | Endpoint | What is read |
|---|---|---|
| EIA Open Data API v2 | `GET /v2/petroleum/pri/gnd/data/` | weekly regular gasoline, Florida and U.S.: `period`, `value` |
| Google Places API (New) | `POST /v1/places:searchNearby` | station `id`, name, coordinates, `fuelOptions.fuelPrices[]` |
| Google Routes API v2 | `POST /directions/v2:computeRoutes` | `distanceMeters`, `duration`, `polyline.encodedPolyline` |
| fueleconomy.gov (EPA/DOE) | `GET /ws/rest/vehicle/...` | EPA label mpg: `city08`, `comb08`, `highway08`, `fuelType` |
| Groq (OpenAI-compatible) | `POST /openai/v1/chat/completions` | the explanatory text (no numbers trusted); free tier, used first |
| Anthropic Messages API | `POST /v1/messages` | the same, used when no Groq key is set |

The weekly EIA series is cached to `data/eia_weekly.csv` and reused when the API is unreachable.
Google responses are **never** written to disk: their terms allow storing only place IDs, which
is also why the synthetic test fixtures are generated rather than recorded.

The app runs in two modes. `fixture` needs no keys at all and generates synthetic data, clearly
labelled on screen; `google` uses the live APIs. Both Google calls send a field mask, so only
the fields above are requested and billed.

## 3. Exploratory data analysis

![EDA tab](../screenshots/04-eda.jpg)

The U.S. weekly series covers **1,247 weeks** (2003 to 2026); EIA's Florida series starts later,
on 26 May 2003, so the EDA uses the **1,227 weeks** both share (through 23 November 2026). An earlier version counted the 20
U.S.-only weeks as "missing" and filled them by copying the first Florida price backwards, which
invented data and lowered the mean (2.801 → 2.779); validating the series against the EIA API
showed there is no gap inside it, so those weeks are now left out and reported as such. **18 price
shocks** are flagged at a threshold the user can move (default: 3 standard deviations of the weekly
change). Outlier treatment is a choice offered to the user, "keep" or "interpolate", because a
price shock in gasoline is often a real event rather than an error. The before/after means and
standard deviations are printed so the effect of the treatment is visible.

Weekly *changes* in Florida and U.S. prices correlate at **r = 0.799**, and the lead-lag analysis
puts the strongest link at **lag 0**: Florida moves with the national market in the same week,
not after it. That result matters for the forecasting question below, because it removes the
obvious candidate predictor (the U.S. price).

Crude oil is the predictor that does lead. Weekly changes in WTI crude (EIA series `PET.RWTC.W`,
Friday values aligned to the following Monday) correlate with Florida pump changes at
**r = 0.46** in the same week and **r = 0.37** one week later, fading to about 0.1 after two
weeks. Pump prices also carry momentum (lag-1 r = 0.23). Seasonality shows too: prices rise on
average from February to April (about +4 cents a week in March) and fall from October to
December.

## 4. Methodology and results

### 4.1 When to fill up: simple methods fail, crude oil helps a little

![Forecast comparison](../screenshots/03-when-to-fill-up.jpg)

Methods were evaluated with **rolling-origin evaluation** against the naive forecast ("next week
equals this week"), at horizons of 1, 2 and 4 weeks. Errors are reported as a ratio to naive, so
below 1.00 means better than naive.

**Negative result: four simple methods.**

| Method | h=1 | h=2 | h=4 |
|---|---|---|---|
| naive | 1.000 | 1.000 | 1.000 |
| drift | 1.010 | 1.004 | 0.999 |
| moving average (4) | 1.682 | 1.317 | 1.201 |
| seasonal naive (52) | 8.675 | 5.071 | 3.352 |

Nothing beats naive at one week. Drift ties it at four weeks (0.999), which is within noise.
Weekly retail gasoline behaves close to a random walk when only its own price is used.

**Positive result: crude oil plus momentum.** The second model regresses the next change in the
Florida pump price on the current pump change, the current crude change and last week's crude
change (ordinary least squares, one fit per horizon, refit on an expanding window every week from
week 104, so each forecast uses only the past). Mean error versus naive, full history:

| Horizon | Model miss | Naive miss | Ratio |
|---|---|---|---|
| 1 week | 5.5 cents | 6.0 cents | 0.91 |
| 2 weeks | 9.0 cents | 9.7 cents | 0.93 |
| 4 weeks | 14.7 cents | 15.1 cents | 0.98 (a tie) |

The edge is real but modest, and it **shrank over time**. Ratio at one week by period: 2005-09
0.82, 2010-14 0.83, 2015-19 0.95, 2020-26 0.97. In recent years the model is close to a tie with
naive, so it should be read as a small, fading advantage, not a trading rule.

The 0.91 above is the replay that scores the model every week (1,122 weeks). The page's
comparison table scores every fourth week (the rolling-origin step), which gives about 0.92 at
one week on the current data (0.925), so the two figures differ only by the sampling of weeks.

The app turns the model into a verdict with a threshold of 3 cents per gallon (an assumption).
Track record on the same weekly test: when it said "wait" (forecast of -3 cents or lower; 198
weeks) the price fell 87% of the time, by 5.8 cents on average; when it said "fill up now"
(+3 cents or more; 235 weeks) the price rose 61% of the time. EIA publishes crude on Wednesdays
and retail on Mondays, so when this week's crude is missing the model uses last week's crude
and says so. That early-week fallback (Monday to Wednesday every week, and the live state
when this was last run) is **weaker**: replayed on the same data with last week's crude, "wait"
was right 78% of 159 calls (against 87% of 198) and "fill up now" 52% of 207 (against 61% of
235), and the one-week ratio by period is 0.85 (2005-09), 0.85 (2010-14), 1.02 (2015-19) and
1.03 (2020-26), so since 2015 it is no better than naive; the full-history one-week ratio is
0.96 instead of 0.91. The page therefore pairs the lighter forecast with its own track record and
says so until EIA posts the crude on Wednesday. The page shows the verdict, its reason, the track record, and the evidence behind
it (correlation by lag, average change by month).

### 4.2 Where to stop: the cheapest station is often the wrong one

![Where to stop](../screenshots/01-where-to-stop.jpg)

*The screenshots of the route pages show the synthetic test mode (made-up stations): Google's
terms do not allow storing Places content, so no screenshot of live stations is kept in the
repository. A live fetch of the same route (2026-11-22) found 85 stations, 57 with a price; the
recommended stop was 0.4 miles and under a minute off the route, saving $1.05, while the
cheapest gas, 21 cents a gallon below that stop, kept only $0.18 after its 10-minute detour. Its figures differ from the measured run below because live prices and Routes detours
move between fetches; that variability is a real property of the data.*

For each station found along the route corridor, the app computes the **net benefit**:

```
net benefit = gallons × (reference price − station price)
              − (extra miles ÷ mpg) × station price      ← fuel burned on the detour
              − value of time × extra minutes ÷ 60        ← the time the detour costs
```

The *reference price* is the median price of stations within 800 m of the route: what the same
fill-up costs without leaving the route. Detours for the best-ranked candidates are measured with
the Routes API on a 10 km stretch of road around each station, with and without the station as a
waypoint; the rest use an out-and-back estimate, and the table says which was used for each row.
Every stop means leaving the road, a stop on the route too, so the smallest measured detour is
subtracted from every measured one.

Validating this against live data changed the method twice. A first version asked Routes for the
whole trip through the station: Google then picked a different road for the entire trip (up to
14 km away from the direct route), so the "detour" measured a route change, 0 extra miles and
11 to 16 extra minutes for every station. A second finding was that the straight out-and-back
estimate is optimistic: on Sarasota → Orlando it gave the recommended station 0.4 mi and under a
minute, while the road around it took 1.4 mi and 8 minutes. The app now measures stations in
the order the estimate ranks them and re-ranks after each, so the recommendation is a measured
one.

How often does price alone pick the wrong station? The app measures it. The same stations are
re-ranked across a grid of fill sizes (5 to 20 gallons) and values of time ($0 to $40/h), which
costs nothing because the ranking is pure math and makes no new API call. In the measured run
(2026-11-16; Sarasota to Orlando, 3 km corridor, 10 gallons, 27.2 mpg, $19/h, 45 mph; 85 stations
found in the corridor), price alone picked the wrong station in **15 of the 20 combinations
(75%)**. That is this route, these stations, on that date, not a general law.

The run itself shows how it happens. The **recommended** stop was **18 cents a gallon** below the
route's reference price, a detour of **0.4 miles / 3 minutes**, with a
net saving of **$0.79** (gross $1.80, minus $0.05 of fuel, minus $0.95 of time). The **cheapest**
gas on the route was **26 cents** below the reference price, but its detour is **1.89 miles / 9.7
minutes**, so its net is **-$0.68**: stopping there *loses* money, and it ranks **#30** of the
priced stations. Choosing on price alone would have cost **$1.47** (the "regret"). The cheapest
station is not merely worse, it is a net loss. The app shows both, so the user can see the
trade-off instead of being told to trust a ranking. (Dollar figures are rounded; the parts are
computed from unrounded miles and minutes. Station names and prices are left out on purpose:
Google's terms do not allow republishing Places content.)

Two things follow, and both are worth stating plainly. First, **the gain per fill-up is small**:
$0.79 on ten gallons is not money that changes anyone's week, and the honest description of what
the app does is that it stops you losing $0.68, not that it earns you $0.79. The value is in
avoiding the bad detour, not in finding the good one. Second, **finding the station is not free**:
at Google's published rates a fresh search costs about $0.32 (up to six Places calls with fuel
prices at $0.04 each, seven Routes calls at $0.01, one map load at $0.007), which is roughly 40%
of what the better choice saves on that fill. Both figures are specific to this run and to a
ten-gallon fill; the gross saving scales with tank size, price dispersion and the value the driver
puts on their time, and the API cost falls inside Google's free monthly tiers at the volumes a
single user generates. But the order of magnitude is the point: as measured here, this is a
decision-quality tool, not a money-making one.

![Map](../screenshots/02-map.jpg)

### 4.3 Do I need to stop, and how much should I buy?

![Fuel plan](../screenshots/05-fuel-plan.jpg)

The recommendation above assumes the driver will stop. Often they do not need to, and when they
do, the right amount to buy depends on how much is already in the tank. The driver can say how
much fuel they have in either of the two ways a car shows it: the **gauge** (E, 1/8 … F) or the
**miles left until the reserve light**. From that, `fuelplan.py` (pure Python, no interface code)
computes:

- **the trip's fuel**: route length from the decoded route polyline, divided by mpg (no extra
  API call);
- **whether a stop is needed**: only if the fuel on board is less than the trip's fuel plus a
  **reserve** (15% of the tank, at least 2 gallons: an assumption, stated as one). Otherwise the
  card says *"No stop needed"* and how much fuel the driver arrives with;
- **which stations are reachable**: each station is projected onto the route, and a station is
  dropped if the driver would reach it below the reserve, so the app never recommends a station
  the car cannot get to;
- **how many gallons to buy at each station**: the saving grows with every gallon bought at a
  station cheaper than the route, so there the answer is to **fill the tank**; at a station that
  is not cheaper, only the **minimum** that reaches the destination with the reserve intact.

These per-station gallons feed the same net-benefit ranking as section 4.2, so the "price is a
bad proxy" panel, the sensitivity table and the language model all use the same figures as the
headline. The tank size is pre-filled from the EPA size class of the looked-up car (compact,
midsize, pickup …), labelled as an estimate and editable, because no free source publishes tank
capacity.

The live run shows why this matters (the screenshot above is the synthetic mode at half a tank), on the same Sarasota to Orlando run (131 miles, 27.2 mpg,
13-gallon tank, so 4.8 gallons for the trip). With a **full** tank the answer is "No stop
needed". At **half** a tank (6.5 gallons, short of 4.8 plus the 2-gallon reserve) the best stop
is the recommended station from the live fetch in section 4.2, buying 9.4 gallons. At a **quarter** tank that station is out of reach
before the reserve, so the recommendation moves to a cheaper station near the start of the route:
**buy 10.3 gallons**, 1.9 miles and 7 minutes off the route, saving **$1.02**. The
station that was best for a driver with fuel to spare is not even an option for one without.

### 4.4 LLM integration: the model may phrase, never calculate

The model receives a closed dictionary of pre-computed facts and is instructed to use only those
numbers. Its output then passes through `validate()`, which extracts every number from the text
and checks each against the facts within a rounding tolerance. If any number cannot be traced,
the app retries once and then falls back to a deterministic template.

This makes hallucination **measurable, not hypothetical**: every answer from the assistant
(a chat panel available on every page) carries a badge saying all its numbers were traced, plus
the share that was traceable on the first attempt when a retry was needed, the number of
attempts, and whether the fallback was used. A
failed API call (wrong key, no credit, network) is reported on screen, so a broken integration
can never be mistaken for a working one.

Checking numbers is not the same as checking conclusions. In testing, the model was asked "Is the
detour worth my time?" and answered that it was *not*, citing a net benefit of "-1.9", while the
app recommended that very stop with a saving of $1.90. Every number in the answer was in the
facts, so the validator passed it: by design it matches numbers and ignores their sign. The fix was to give the model the app's own decision as a fact (`verdict`) and
instruct it never to contradict it; the deterministic template follows the same verdict.

Measured on 2026-11-17 using Groq's free-tier API (model: `qwen/qwen3.8-27b`), no fallback triggered
on any call:

| Feature | Traceable-number rate | Fallback used |
|---|---|---|
| Route explanation (`explain()`) | **100%** | No |
| EDA summary (`ask('eda')`) | **88%** | No |
| Free-text Q&A (`ask('qa')`) | **100%** (answerable question) | No |

The Q&A feature also correctly refused to invent a number when asked about a gallon amount that did
not appear in the facts dict, returning "FACTS cannot answer it" instead of guessing. The average
traceable rate across the three answering cases is **96%**; the validator retried zero times in
any of these runs.

## 5. Engineering

| | |
|---|---|
| Commits | about 130 (2026-11-09 to 2026-12-10) |
| Application code | ~3,850 lines across 22 Python modules |
| Test code | ~3,600 lines across 26 files, **407 tests** |
| Dependencies | pinned exactly; Python 3.11+ |

The architecture keeps the arithmetic away from the interface: **18 of the 22 modules contain no
Streamlit code at all**, which is why the test suite runs in about a minute without a browser,
a network connection, or a single API key. UI behaviour is covered with Streamlit's `AppTest`.

Cost control was a design requirement, not an afterthought. Paid searches run only when the user
presses "Find stations", never on a keystroke; detour calls are capped and memoised for ten
minutes; and the address autocomplete manages its own billing session.

## 6. Limitations

- The crude-oil model's edge over the naive forecast is small (0.91 at one week) and has faded to about 0.97 since 2020; the four simple methods do not beat naive.
- The fuel plan rests on assumptions, labelled as such: a reserve of 15% of the tank (at least
  2 gallons), tank sizes estimated from the EPA size class, and one stop per trip (a trip longer
  than a full tank gets a warning, not a multi-stop plan).
- The detour for most stations is an out-and-back approximation, which is optimistic (it ignores
  exits and lights); only the ten best-ranked stations are measured on roads, to cap API cost. As a
  result the measured share of wrong picks mixes two detour methods. Measured detours are
  traffic-unaware and relative to the easiest stop found.
- Station prices come from Google and can be stale; every price is editable in the interface.
- Fuel price data is Florida and U.S. only.

## 7. Team collaboration and lessons learned

This was an individual project. I used an AI coding assistant throughout, and the work was
deciding what to keep: checking its numbers against the data, rejecting changes that broke the
tests, and keeping the arithmetic in plain functions I could test without a browser.

A few lessons cost real time:

- **Pin every dependency.** An early setup failed on an older Python version; pinning exact
  versions made the app install the same way on my machine and on Streamlit Cloud.
- **Make failures visible.** The app falls back to saved or synthetic data when an API fails,
  which kept it running but at first hid real errors. Every fallback now says so on screen.
- **Report the negative result.** The simple forecasting methods did not beat the naive
  "next week = this week" guess, and the crude-oil model beats it only by a small margin. I
  reported that instead of tuning a model until it looked better.
