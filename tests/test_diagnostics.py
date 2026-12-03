"""Diagnostics."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

from custom_components.canada_tides.diagnostics import async_get_config_entry_diagnostics

from .conftest import NOW, mock_api, station


async def test_diagnostics(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await async_get_config_entry_diagnostics(hass, entry) == {
        "station": station("90001").as_dict(),
        "last_update_success": True,
        "observation": {"time": "2026-07-01T12:00:00+00:00", "value": 3.0},
        "prediction": {"time": "2026-07-01T12:00:00+00:00", "value": 2.8},
        "surge": 0.2,
        "extremes": 30,
        "upcoming_extremes": 27,
        "extremes_updated": "2026-07-01T12:00:30+00:00",
    }


async def test_diagnostics_without_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock, data={("s-harbour", "wlo"): [], ("s-harbour", "wlp"): [], ("s-harbour", "wlp-hilo"): []})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=5))
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["observation"] is None
    assert diagnostics["prediction"] is None
    assert diagnostics["extremes_updated"] is None
    assert diagnostics["extremes"] == 0
