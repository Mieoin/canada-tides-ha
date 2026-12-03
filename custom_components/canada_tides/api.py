"""Client for the CHS Integrated Water Level System API (no Home Assistant imports).

Public, no key: https://api-iwls.dfo-mpo.gc.ca/swagger-ui/index.html. CHS allows 3 requests per second and
30 per minute from one address, so requests from one client are spaced out.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import time
from typing import Any

import aiohttp

from .const import API_BASE, MIN_REQUEST_SPACING, REQUEST_TIMEOUT
from .models import Reading, Station


class IwlsError(Exception):
    """The water level service could not answer."""


class IwlsConnectionError(IwlsError):
    """No answer: network trouble or a timeout."""


class IwlsResponseError(IwlsError):
    """An answer that isn't the expected data (HTTP error, rate limit, not JSON)."""


def _utc(moment: datetime) -> str:
    """The API's time format: ISO 8601 in UTC with a Z."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class IwlsClient:
    """Reads stations and water levels."""

    def __init__(self, session: aiohttp.ClientSession, base: str = API_BASE, spacing: float = MIN_REQUEST_SPACING):
        self._session = session
        self._base = base.rstrip("/")
        self._spacing = spacing
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        async with self._lock:
            wait = self._last_request + self._spacing - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                async with self._session.get(
                    f"{self._base}/{path}",
                    params=params,
                    headers={"Accept": "application/json"},
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                ) as response:
                    if response.status == 429:
                        raise IwlsResponseError("rate limited by the water level service (HTTP 429)")
                    if response.status != 200:
                        raise IwlsResponseError(f"HTTP {response.status} for {path}")
                    try:
                        return await response.json(content_type=None)
                    except ValueError as err:
                        raise IwlsResponseError(f"not JSON: {path}") from err
            except (aiohttp.ClientError, TimeoutError) as err:
                raise IwlsConnectionError(f"{type(err).__name__} for {path}") from err
            finally:
                self._last_request = time.monotonic()

    async def stations(self) -> list[Station]:
        """Every station CHS lists (about 1,600)."""
        data = await self._get("stations")
        if not isinstance(data, list):
            raise IwlsResponseError("station list is not a list")
        stations = []
        for raw in data:
            try:
                stations.append(Station.from_api(raw))
            except (KeyError, TypeError, ValueError):
                continue
        return stations

    async def readings(self, station_id: str, series: str, start: datetime, end: datetime) -> list[Reading]:
        """A time series between two moments, oldest first."""
        data = await self._get(
            f"stations/{station_id}/data",
            {"time-series-code": series, "from": _utc(start), "to": _utc(end)},
        )
        if not isinstance(data, list):
            raise IwlsResponseError(f"{series} data is not a list")
        readings = []
        for raw in data:
            try:
                reading = Reading.from_api(raw)
            except (AttributeError, TypeError, ValueError):
                continue
            if reading is not None:
                readings.append(reading)
        return sorted(readings, key=lambda reading: reading.time)
