"""The public demo (no keys): it opens on a sample trip whose cheapest station is not the best
stop, uses the saved EIA data, says how old that data is, and never talks to visitors in
environment variables."""
from pathlib import Path

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from fuelstop import config, services
from fuelstop.core import recommend
from fuelstop.core.detour import DEFAULTS, rank_stations, reference_price
from fuelstop.core.insight import decision_grid
from fuelstop.providers import fixtures, fueleconomy

APP = Path(__file__).resolve().parent.parent / "app.py"
WHERE = ":material/local_gas_station: Where to stop"
WHEN = ":material/calendar_month: When to fill up"
EDA = ":material/analytics: EDA"
DEV_WORDS = ("PROVIDER=", "API_KEY", ".env", "fixture")


@pytest.fixture(autouse=True)
def public_demo(monkeypatch):
    st.cache_data.clear()
    monkeypatch.setattr(config, "PROVIDER", "fixture")
    monkeypatch.setattr(config, "USE_SAVED_SERIES", True)
    for key in ("GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(fueleconomy, "_get",
                        lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    yield
    st.cache_data.clear()


def start(tab):
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.session_state["main_tabs"] = tab
    app.run()
    assert not app.exception
    return app


def visible(app):
    return " ".join([*(m.value for m in app.markdown), *(c.value for c in app.caption),
                     *(i.value for i in app.info), *(h.value for h in app.header),
                     *(str(h.proto.body) for h in app.get("html"))])


# ---- what opens --------------------------------------------------------------------------
@pytest.mark.parametrize("flag, provider, key, expected", [
    (None, "fixture", None, True),       # the public demo
    (None, "google", None, True),        # google asked for, no key: sample data, so the demo
    (None, "google", "k", False),        # real data: never search (and bill) on opening
    ("0", "fixture", None, False),
    ("1", "google", "k", True),
])
def test_the_demo_trip_opens_by_itself_only_without_live_data(flag, provider, key, expected):
    assert config.opens_on_demo_trip(flag, provider, key) is expected


def test_the_sample_trip_shows_that_the_cheapest_station_is_not_the_best_stop():
    sts = services.load_trip(provider="fixture")["stations"]
    p_ref = reference_price(sts)
    ranked = rank_stations(sts, p_ref, DEFAULTS["gallons"], DEFAULTS["mpg"],
                           DEFAULTS["value_of_time"], DEFAULTS["speed_mph"])
    cheap = recommend.cheapest(ranked)
    assert recommend.recommend(ranked)["verdict"] == "go"
    assert ranked[0]["net_benefit"] - cheap["net_benefit"] >= 0.5
    # ...and it is a real trade-off: with other settings the cheapest station does win.
    cells = decision_grid(sts, p_ref, DEFAULTS["mpg"], DEFAULTS["speed_mph"])["cells"]
    assert {c["cheapest_won"] for c in cells} == {True, False}


def test_moving_the_value_of_time_changes_the_recommended_stop():
    app = start(WHERE)
    before = app.header[0].value
    assert "cheapest gas on this route" not in visible(app)
    app.slider(key="vot").set_value(5.0).run()
    assert not app.exception and app.header[0].value != before


# ---- the weekly prices -------------------------------------------------------------------
def test_without_keys_the_weekly_prices_are_the_saved_eia_data():
    df, label = services.load_series("fixture")
    assert label == services.SAVED_LABEL
    assert df.equals(services.load_cached_series())


def test_without_a_saved_copy_the_weekly_prices_are_synthetic(monkeypatch, tmp_path):
    monkeypatch.setattr(services, "CACHE_PATH", str(tmp_path / "none.csv"))
    df, label = services.load_series("fixture")
    assert label == "synthetic" and len(df) == len(fixtures.synthetic_eia())


def test_the_fill_up_verdict_says_which_week_it_is_for():
    last = services.load_cached_series()["florida"].dropna().index[-1]
    assert f"week of {last:%b %d, %Y}" in " ".join(i.value for i in start(WHEN).info)


def test_the_assistant_knows_the_verdict_is_for_a_past_week():
    import json
    facts = [json.loads(j.value) for j in start(WHERE).json]
    assert any("not today" in f.get("timing_week", "") for f in facts)


# ---- wording -----------------------------------------------------------------------------
@pytest.mark.parametrize("tab", [WHERE, WHEN, EDA])
def test_visitors_never_read_developer_words(tab):
    app = start(tab)
    if tab == EDA:
        next(b for b in app.button if b.label == "Summarize the EDA").click().run()
        assert not app.exception
    text = visible(app)
    assert [w for w in DEV_WORDS if w in text] == []
    assert "Sample stations" in text
