"""The water level API client."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.canada_tides.api import IwlsClient, IwlsConnectionError, IwlsError, IwlsResponseError
from custom_components.canada_tides.const import API_BASE
from custom_components.canada_tides.models import Reading

from .conftest import NOW, STATIONS, mock_api, requested


@pytest.fixture
async def client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> IwlsClient:
    return IwlsClient(async_get_clientsession(hass))


async def test_stations(client: IwlsClient, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock)
    stations = await client.stations()
    # The entry without coordinates is skipped.
    assert [s.code for s in stations] == [raw["code"] for raw in STATIONS[:-1]]
    assert aioclient_mock.mock_calls[0][3] == {"Accept": "application/json"}


async def test_stations_not_a_list(client: IwlsClient, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, stations={"message": "maintenance"})
    with pytest.raises(IwlsResponseError, match="not a list"):
        await client.stations()


async def test_readings(client: IwlsClient, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(
        aioclient_mock,
        data={
            ("s1", "wlo"): [
                {"eventDate": "2026-07-01T12:01:00Z", "value": 2.0},
                {"eventDate": "2026-07-01T12:00:00Z", "value": 1.9},
                {"eventDate": "2026-07-01T12:02:00Z", "value": None},
                {"eventDate": "garbage", "value": 1.0},
                "not a dict",
            ]
        },
    )
    start = datetime(2026, 7, 1, 5, 0, 15, tzinfo=timezone(timedelta(hours=-7)))
    found = await client.readings("s1", "wlo", start, start + timedelta(hours=1))
    assert found == [
        Reading(datetime(2026, 7, 1, 12, tzinfo=UTC), 1.9),
        Reading(datetime(2026, 7, 1, 12, 1, tzinfo=UTC), 2.0),
    ]
    url = requested(aioclient_mock, "wlo")[0]
    assert url.startswith(f"{API_BASE}/stations/s1/data?time-series-code=wlo&from=")
    assert "from=2026-07-01T12:00:15Z&to=2026-07-01T13:00:15Z" in url


async def test_readings_not_a_list(client: IwlsClient, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, data={("s1", "wlp"): {"error": "x"}})
    with pytest.raises(IwlsResponseError, match="wlp data is not a list"):
        await client.readings("s1", "wlp", NOW, NOW)


@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (429, IwlsResponseError, "rate limited"),
        (400, IwlsResponseError, "HTTP 400"),
        (aiohttp.ClientConnectionError(), IwlsConnectionError, "ClientConnectionError"),
        (TimeoutError(), IwlsConnectionError, "TimeoutError"),
    ],
)
async def test_errors(
    client: IwlsClient, aioclient_mock: AiohttpClientMocker, answer: object, error: type[IwlsError], message: str
) -> None:
    mock_api(aioclient_mock, data={("s1", "wlo"): answer})
    with pytest.raises(error, match=message):
        await client.readings("s1", "wlo", NOW, NOW)


async def test_not_json(client: IwlsClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API_BASE}/stations", text="<html>down</html>")
    with pytest.raises(IwlsResponseError, match="not JSON"):
        await client.stations()


async def test_requests_are_spaced(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, no_request_spacing: AsyncMock
) -> None:
    mock_api(aioclient_mock)
    client = IwlsClient(async_get_clientsession(hass), spacing=0.4)
    # Only the client's clock (patching time.monotonic itself would move the event loop's too).
    with patch("custom_components.canada_tides.api.time") as clock:
        clock.monotonic.side_effect = [100.0, 100.1, 100.2, 100.9, 101.0, 101.4, 102.0, 102.1]
        await client.stations()  # 100.0: first request, no wait; done at 100.1
        await client.stations()  # 100.2: waits 0.3 s; done at 100.9
        await client.stations()  # 101.0: waits 0.3 s; done at 101.4
        await client.stations()  # 102.0: more than 0.4 s later, no wait
    waits = [round(call.args[0], 3) for call in no_request_spacing.await_args_list]
    assert waits == [0.3, 0.3]
