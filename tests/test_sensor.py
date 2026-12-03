"""The sensors each kind of station gets, and their values."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.canada_tides.const import ATTRIBUTION, DOMAIN

from .conftest import NOW, make_entry, mock_api, requested


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_gauge_with_tides(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    await _setup(hass, entry)

    level = hass.states.get("sensor.harbour_gauge_water_level")
    assert level is not None
    assert level.state == "3.0"
    assert level.attributes["unit_of_measurement"] == "m"
    assert level.attributes["device_class"] == "distance"
    assert level.attributes["state_class"] == "measurement"
    assert level.attributes["observed_at"] == "2026-07-01T12:00:00+00:00"
    assert level.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION

    predicted = hass.states.get("sensor.harbour_gauge_predicted_water_level")
    assert predicted is not None
    assert predicted.state == "2.8"
    assert predicted.attributes["predicted_for"] == "2026-07-01T12:00:00+00:00"
    surge = hass.states.get("sensor.harbour_gauge_surge")
    assert surge is not None
    assert surge.state == "0.2"
    assert "observed_at" not in surge.attributes

    tide = hass.states.get("sensor.harbour_gauge_tide")
    assert tide is not None
    assert tide.state == "rising"
    assert tide.attributes["options"] == ["rising", "falling"]
    extremes = tide.attributes["extremes"]
    assert extremes[0] == {"time": "2026-06-30T23:20:30+00:00", "height": 0.9, "type": "low"}
    assert len(extremes) == 30

    states = {
        key: hass.states.get(f"sensor.harbour_gauge_{key}")
        for key in ("next_high_tide", "next_high_tide_height", "next_low_tide", "next_low_tide_height")
    }
    assert {key: state.state if state else None for key, state in states.items()} == {
        "next_high_tide": "2026-07-01T17:56:30+00:00",
        "next_high_tide_height": "4.1",
        "next_low_tide": "2026-07-02T00:08:30+00:00",
        "next_low_tide_height": "0.9",
    }
    height = states["next_high_tide_height"]
    assert height is not None
    assert "state_class" not in height.attributes

    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "90001"), entry.entry_id)
    assert device is not None
    assert (device.name, device.manufacturer, device.model, device.serial_number) == (
        "Harbour Gauge",
        "Fisheries and Oceans Canada",
        "Water level station",
        "90001",
    )
    assert device.configuration_url == "https://www.tides.gc.ca/en/stations/90001"
    assert er.async_get(hass).async_get("sensor.harbour_gauge_tide").unique_id == "90001_tide"  # type: ignore[union-attr]


async def test_gauge_only(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    """A gauge on a river or lake: no tides."""
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    entry = make_entry("90003")
    entry.add_to_hass(hass)
    await _setup(hass, entry)
    assert [state.entity_id for state in hass.states.async_all("sensor")] == ["sensor.inner_basin_water_level"]
    assert requested(aioclient_mock, "wlp") == requested(aioclient_mock, "wlp-hilo") == []


async def test_predictions_only(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    """A place in the tide tables without a working gauge."""
    freezer.move_to(NOW)
    mock_api(aioclient_mock)
    entry = make_entry("00777")
    entry.add_to_hass(hass)
    await _setup(hass, entry)
    assert sorted(state.entity_id for state in hass.states.async_all("sensor")) == [
        "sensor.cove_next_high_tide",
        "sensor.cove_next_high_tide_height",
        "sensor.cove_next_low_tide",
        "sensor.cove_next_low_tide_height",
        "sensor.cove_predicted_water_level",
        "sensor.cove_tide",
    ]
    assert requested(aioclient_mock, "wlo") == []
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "00777"), entry.entry_id)
    assert device is not None
    assert device.model == "Tide prediction station"


async def test_silent_gauge(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """No reading in the last hour: the gauge's sensors are unavailable, the predictions aren't."""
    freezer.move_to(NOW)
    mock_api(aioclient_mock, data={("s-harbour", "wlo"): []})
    await _setup(hass, entry)
    assert hass.states.get("sensor.harbour_gauge_water_level").state == STATE_UNAVAILABLE  # type: ignore[union-attr]
    assert hass.states.get("sensor.harbour_gauge_surge").state == STATE_UNAVAILABLE  # type: ignore[union-attr]
    assert hass.states.get("sensor.harbour_gauge_predicted_water_level").state == "2.8"  # type: ignore[union-attr]
