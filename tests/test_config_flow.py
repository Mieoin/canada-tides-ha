"""Adding a station."""

from __future__ import annotations

from typing import Any

import aiohttp
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.canada_tides.const import CONF_STATION, DOMAIN

from .conftest import STATIONS, make_entry, mock_api, requested, station

pytestmark = pytest.mark.usefixtures("home")


def _field(result: Any) -> tuple[Any, list[dict[str, str]]]:
    """The station field's default and options."""
    (key,) = result["data_schema"].schema
    selector = result["data_schema"].schema[key]
    return key.default(), selector.config["options"]


async def _start(hass: HomeAssistant) -> Any:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_nearest_live_gauge_preselected(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    default, options = _field(result)
    assert default == "90001"
    assert options == [
        {"value": "90002", "label": "Old Wharf (90002), 3.8 km: tide predictions only"},
        {"value": "90001", "label": "Harbour Gauge (90001), 5.6 km: gauge and tide predictions"},
        {"value": "90003", "label": "Inner Basin (90003), 11.4 km: gauge only"},
        {"value": "00777", "label": "Cove (00777), 21.3 km: tide predictions only"},
        {"value": "90004", "label": "Far Point (90004), 41.1 km: gauge and tide predictions"},
    ]
    # One check was enough.
    assert len(requested(aioclient_mock, "wlo")) == 1

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATION: "90001"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Harbour Gauge"
    assert result["data"] == {CONF_STATION: station("90001").as_dict()}
    assert result["result"].unique_id == "90001"


async def test_silent_gauges_are_skipped(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, data={("s-harbour", "wlo"): [], ("s-basin", "wlo"): aiohttp.ClientConnectionError()})
    default, _options = _field(await _start(hass))
    assert default == "90004"


async def test_no_live_gauge_nearest_tides(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, data={(sid, "wlo"): [] for sid in ("s-harbour", "s-basin", "s-far")})
    default, _options = _field(await _start(hass))
    assert default == "90002"


async def test_no_tides_nearest_station(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    only_basin = [raw for raw in STATIONS if raw["code"] == "90003"]
    mock_api(aioclient_mock, stations=only_basin, data={("s-basin", "wlo"): []})
    default, _options = _field(await _start(hass))
    assert default == "90003"


@pytest.mark.parametrize(("language", "label"), [("fr-CA", "marégraphe et prédictions"), ("de", "gauge and tide")])
async def test_labels_language(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, language: str, label: str
) -> None:
    hass.config.language = language
    mock_api(aioclient_mock)
    _default, options = _field(await _start(hass))
    assert label in options[1]["label"]


async def test_typed_code(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A station further away by its code, leading zeros optional."""
    mock_api(aioclient_mock)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATION: " 777 "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Cove"


@pytest.mark.parametrize("code", ["12", "90005"])
async def test_unknown_or_empty_station(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, code: str) -> None:
    mock_api(aioclient_mock)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATION: code})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STATION: "unknown_station"}
    # The list and the live check aren't repeated.
    assert len(requested(aioclient_mock)) == 2
    assert _field(result)[0] == "90001"


async def test_already_configured(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    make_entry("90001").add_to_hass(hass)
    mock_api(aioclient_mock)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATION: "90001"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_service_down(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, stations=aiohttp.ClientConnectionError())
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_no_stations(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, stations=[raw for raw in STATIONS if raw["code"] == "90005"])
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_stations"
