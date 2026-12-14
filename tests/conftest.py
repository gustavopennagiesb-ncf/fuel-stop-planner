"""Most app tests check what the app does with a trip and a car. The app now opens empty, so
they start from the demo trip (Sarasota → Orlando, a 27.2 mpg car) through config.DEMO_TRIP;
tests/test_empty_start.py turns it off to check the empty start itself."""
import functools

import pytest
import streamlit as st

from fuelstop import config
from fuelstop.providers import fixtures


@pytest.fixture(autouse=True)
def demo_trip(monkeypatch):
    monkeypatch.setattr(config, "DEMO_TRIP", True)
    monkeypatch.setattr(config, "USE_SAVED_SERIES", False)  # figures must not move with the file


@pytest.fixture
def sample_without_a_good_stop(monkeypatch):
    """A sample of stations where, with about 30 miles of fuel left, no reachable stop clears the
    minimum saving (the demo's own sample has one that does)."""
    monkeypatch.setattr(fixtures, "synthetic_stations",
                        functools.partial(fixtures.synthetic_stations, seed=7))
    st.cache_data.clear()  # the app caches the trip across tests
    yield
    st.cache_data.clear()
