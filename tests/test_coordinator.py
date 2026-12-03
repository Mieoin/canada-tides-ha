"""Refreshes: partial failures, the high/low cache, surge matching, rising and falling."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

from custom_components.canada_tides.coordinator import TideCoordinator, TideData
from custom_components.canada_tides.models import TideType

from .conftest import EXTREMES, NOW, OBSERVED, PREDICTED, extremes_at, minutes, mock_api, requested


async def _coordinator(hass: HomeAssistant, entry: MockConfigEntry) -> TideCoordinator:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator: TideCoordinator = entry.runtime_data
    return coordinator


async def test_extremes_cached_for_six_hours(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    coordinator = await _coordinator(hass, entry)
    assert len(requested(aioclient_mock, "wlp-hilo")) == 1
    assert coordinator.data.extremes_updated == NOW

    freezer.tick(timedelta(hours=5, minutes=55))
    await coordinator.async_refresh()
    assert len(requested(aioclient_mock, "wlp-hilo")) == 1
    assert len(requested(aioclient_mock, "wlo")) == 2

    freezer.tick(timedelta(minutes=5))
    mock_api(aioclient_mock, data={("s-harbour", "wlp-hilo"): extremes_at(NOW + timedelta(hours=6))})
    await coordinator.async_refresh()
    assert len(requested(aioclient_mock, "wlp-hilo")) == 1
    assert coordinator.data.extremes_updated == NOW + timedelta(hours=6)


async def test_short_extremes_list_retried(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock, data={("s-harbour", "wlp-hilo"): EXTREMES[:5]})  # 3 past, 2 to come
    coordinator = await _coordinator(hass, entry)
    assert len(coordinator.data.upcoming(NOW)) == 2
    await coordinator.async_refresh()
    assert len(requested(aioclient_mock, "wlp-hilo")) == 2


@pytest.mark.parametrize("answer", [aiohttp.ClientConnectionError(), [], [EXTREMES[0]]])
async def test_failed_extremes_keep_the_cache(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    answer: object,
) -> None:
    """An error, an empty list or a single event: the previous list stays."""
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    coordinator = await _coordinator(hass, entry)
    before = coordinator.data.extremes

    freezer.tick(timedelta(hours=7))
    mock_api(aioclient_mock, data={("s-harbour", "wlp-hilo"): answer})
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data.extremes == before
    assert coordinator.data.extremes_updated == NOW


async def test_only_cached_extremes_left(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The service is down, but the cached highs and lows still cover the coming days."""
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    coordinator = await _coordinator(hass, entry)

    freezer.tick(timedelta(minutes=5))
    down = aiohttp.ClientConnectionError()
    mock_api(aioclient_mock, data={("s-harbour", series): down for series in ("wlo", "wlp", "wlp-hilo")})
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data.observation is None
    assert coordinator.data.prediction is None
    assert hass.states.get("sensor.harbour_gauge_water_level").state == "unavailable"  # type: ignore[union-attr]
    assert hass.states.get("sensor.harbour_gauge_next_high_tide").state == "2026-07-01T17:56:30+00:00"  # type: ignore[union-attr]

    # A week later the cache has run out: the refresh fails.
    freezer.tick(timedelta(days=8))
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert hass.states.get("sensor.harbour_gauge_next_high_tide").state == "unavailable"  # type: ignore[union-attr]


async def test_gauge_fails_predictions_work(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock, data={("s-harbour", "wlo"): 503})
    coordinator = await _coordinator(hass, entry)
    assert coordinator.last_update_success
    assert coordinator.data.observation is None
    assert coordinator.data.surge is None
    assert coordinator.data.prediction is not None


async def test_surge_needs_a_matching_prediction(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Predictions at another resolution (15 minutes) don't line up with the latest reading."""
    freezer.move_to(NOW)
    quarter_hours = [reading for reading in PREDICTED if reading["eventDate"][14:16] in ("00", "15", "30", "45")]
    mock_api(aioclient_mock, data={("s-harbour", "wlo"): OBSERVED[:-1], ("s-harbour", "wlp"): quarter_hours})
    coordinator = await _coordinator(hass, entry)
    assert coordinator.data.observation is not None
    assert coordinator.data.prediction is not None
    assert coordinator.data.prediction.value == 2.8
    assert coordinator.data.surge is None


async def test_predictions_only_in_the_future(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock, data={("s-harbour", "wlp"): minutes(NOW + timedelta(minutes=1), 5, lambda i: 1.0)})
    coordinator = await _coordinator(hass, entry)
    assert coordinator.data.prediction is None
    assert coordinator.data.surge is None


async def test_falling_tide(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """After the high at 17:56:30 the tide goes out until the low at 00:08:30."""
    freezer.move_to(NOW + timedelta(hours=6))
    mock_api(aioclient_mock)
    await _coordinator(hass, entry)
    assert hass.states.get("sensor.harbour_gauge_tide").state == "falling"  # type: ignore[union-attr]
    assert hass.states.get("sensor.harbour_gauge_next_high_tide").state == "2026-07-02T06:20:30+00:00"  # type: ignore[union-attr]


def test_tide_data_without_extremes() -> None:
    data = TideData()
    assert data.upcoming(NOW) == []
    assert data.next_tide(TideType.HIGH, NOW) is None
    assert data.rising(NOW) is None
