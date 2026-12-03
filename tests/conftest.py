"""Shared fixtures for the Canada Tides tests.

All stations, places and water levels here are made up: no data from the Canadian Hydrographic Service is
copied into the repository (its licence doesn't allow passing the data on), and no real home location.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

from custom_components.canada_tides.const import API_BASE, CONF_STATION, DOMAIN
from custom_components.canada_tides.models import Station

pytest_plugins = "pytest_homeassistant_custom_component"

#: A made-up home on a made-up coast.
HOME = (46.95, -60.05)
#: Mid-minute, so "the current minute" is unambiguous.
NOW = datetime(2026, 7, 1, 12, 0, 30, tzinfo=UTC)


def _series(*codes: str) -> list[dict[str, str]]:
    return [{"code": code, "id": f"ts-{code}", "nameEn": code} for code in codes]


def _station(sid: str, code: str, name: str, lat: float, lon: float, operating: bool, *codes: str) -> dict[str, Any]:
    return {
        "id": sid,
        "code": code,
        "officialName": name,
        "latitude": lat,
        "longitude": lon,
        "operating": operating,
        "type": "PERMANENT",
        "timeSeries": _series(*codes),
    }


#: Distances from HOME: Nothing Here 0.6 km, Old Wharf 3.7, Harbour Gauge 5.6, Inner Basin 10.8, Cove 21, Far Point 41.
STATIONS: list[dict[str, Any]] = [
    _station("s-harbour", "90001", "Harbour Gauge", 47.00, -60.05, True, "wlo", "wlp", "wlp-hilo"),
    _station("s-wharf", "90002", "Old Wharf", 46.95, -60.00, False, "wlo", "wlp", "wlp-hilo"),
    _station("s-basin", "90003", "Inner Basin", 46.85, -60.08, True, "wlo"),
    _station("s-far", "90004", "Far Point", 47.32, -60.05, True, "wlo", "wlp", "wlp-hilo"),
    _station("s-none", "90005", "Nothing Here", 46.955, -60.05, False),
    _station("s-cove", "00777", "Cove", 46.95, -60.33, False, "wlp", "wlp-hilo"),
    {"id": "s-broken", "code": "90009", "officialName": "Broken"},  # no coordinates: skipped
]


def station(code: str) -> Station:
    """A station from STATIONS."""
    return Station.from_api(next(raw for raw in STATIONS if raw["code"] == code))


def _z(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def minutes(start: datetime, count: int, value: Callable[[int], float]) -> list[dict[str, Any]]:
    """1-minute readings as the API returns them."""
    return [
        {"eventDate": _z(start + timedelta(minutes=i)), "value": value(i), "qcFlagCode": "1", "timeSeriesId": "ts"}
        for i in range(count)
    ]


MINUTE = NOW.replace(second=0)
#: The gauge: one reading a minute up to the current minute, rising 1 mm a minute to 3.000 m.
OBSERVED = minutes(MINUTE - timedelta(minutes=59), 60, lambda i: round(2.941 + i * 0.001, 3))
#: Predictions: an hour back to 10 minutes ahead; 2.800 m at the current minute, so the surge is +0.200 m.
PREDICTED = minutes(MINUTE - timedelta(minutes=60), 71, lambda i: round(2.74 + i * 0.001, 3))


def extremes_at(start: datetime) -> list[dict[str, Any]]:
    """Alternating highs and lows every ~6 h 12 min, from 13 h before `start` to a week after."""
    out = []
    moment, high = start - timedelta(hours=12, minutes=40), False
    while moment < start + timedelta(days=7):
        out.append({"eventDate": _z(moment), "value": 4.1 if high else 0.9, "qcFlagCode": "1"})
        moment += timedelta(hours=6, minutes=12)
        high = not high
    return out


#: Before NOW: low 23:20, high 05:32, low 11:44; after: high 17:56 (4.1 m), low 00:08 (0.9 m), ...
EXTREMES = extremes_at(NOW)


def mock_api(
    aioclient_mock: AiohttpClientMocker,
    stations: Any = STATIONS,
    data: dict[tuple[str, str], Any] | None = None,
) -> None:
    """Register the API's answers. `data` maps (station id, series) to a JSON body, or an exception to raise."""
    answers: dict[tuple[str, str], Any] = {
        ("s-harbour", "wlo"): OBSERVED,
        ("s-harbour", "wlp"): PREDICTED,
        ("s-harbour", "wlp-hilo"): EXTREMES,
        ("s-basin", "wlo"): OBSERVED,
        ("s-wharf", "wlp"): PREDICTED,
        ("s-wharf", "wlp-hilo"): EXTREMES,
        ("s-cove", "wlp"): PREDICTED,
        ("s-cove", "wlp-hilo"): EXTREMES,
        ("s-far", "wlo"): OBSERVED,
        ("s-far", "wlp"): PREDICTED,
        ("s-far", "wlp-hilo"): EXTREMES,
    }
    answers.update(data or {})
    aioclient_mock.clear_requests()
    if isinstance(stations, BaseException):
        aioclient_mock.get(f"{API_BASE}/stations", exc=stations)
    else:
        aioclient_mock.get(f"{API_BASE}/stations", json=stations)
    for (sid, series), body in answers.items():
        url = f"{API_BASE}/stations/{sid}/data?time-series-code={series}"
        if isinstance(body, BaseException):
            aioclient_mock.get(url, exc=body)
        elif isinstance(body, int):
            aioclient_mock.get(url, status=body)
        else:
            aioclient_mock.get(url, json=body)


def requested(aioclient_mock: AiohttpClientMocker, series: str | None = None) -> list[str]:
    """The URLs called, optionally only those for one time series."""
    urls = [str(call[1]) for call in aioclient_mock.mock_calls]
    if series is None:
        return urls
    return [url for url in urls if f"time-series-code={series}&" in url + "&"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Load custom_components/ in every test."""


@pytest.fixture(autouse=True)
def no_request_spacing() -> Iterator[AsyncMock]:
    """The client waits between requests (CHS rate limits); not in tests."""
    with patch("custom_components.canada_tides.api.asyncio.sleep", new_callable=AsyncMock) as sleep:
        yield sleep


@pytest.fixture
def home(hass: HomeAssistant) -> None:
    """Put the home location among the made-up stations."""
    hass.config.latitude, hass.config.longitude = HOME


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """A config entry for Harbour Gauge (gauge, predictions, highs and lows)."""
    config_entry = make_entry("90001")
    config_entry.add_to_hass(hass)
    return config_entry


def make_entry(code: str) -> MockConfigEntry:
    """A config entry for a station from STATIONS."""
    found = station(code)
    return MockConfigEntry(
        domain=DOMAIN, title=found.name, unique_id=found.code, data={CONF_STATION: found.as_dict()}, version=1
    )
