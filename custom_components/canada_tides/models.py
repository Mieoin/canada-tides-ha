"""Stations, readings and high/low tides from the CHS water level API (no Home Assistant imports)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import math
from typing import Any

from .const import EXTREMES, OBSERVED, PREDICTED

EARTH_RADIUS_KM = 6371.0


@dataclass(frozen=True, slots=True)
class Station:
    """A water level station: a live gauge, a place with tide predictions, or both."""

    id: str
    code: str
    name: str
    latitude: float
    longitude: float
    operating: bool
    time_series: frozenset[str]

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Station:
        """From an entry of GET /stations."""
        return cls(
            id=str(raw["id"]),
            code=str(raw["code"]),
            name=str(raw.get("officialName") or raw["code"]),
            latitude=float(raw["latitude"]),
            longitude=float(raw["longitude"]),
            operating=bool(raw.get("operating")),
            time_series=frozenset(str(ts["code"]) for ts in raw.get("timeSeries") or [] if ts.get("code")),
        )

    @property
    def observed(self) -> bool:
        """A gauge that is reporting (stations no longer operating keep their old series listed)."""
        return self.operating and OBSERVED in self.time_series

    @property
    def predicted(self) -> bool:
        """Water level predictions (tidal stations)."""
        return PREDICTED in self.time_series

    @property
    def extremes(self) -> bool:
        """High and low tide predictions."""
        return EXTREMES in self.time_series

    @property
    def usable(self) -> bool:
        """Anything this integration can show."""
        return self.observed or self.predicted or self.extremes

    def as_dict(self) -> dict[str, Any]:
        """JSON-friendly form for the config entry."""
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "operating": self.operating,
            "time_series": sorted(self.time_series),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Station:
        """Inverse of as_dict."""
        return cls(
            id=data["id"],
            code=data["code"],
            name=data["name"],
            latitude=data["latitude"],
            longitude=data["longitude"],
            operating=data["operating"],
            time_series=frozenset(data["time_series"]),
        )


@dataclass(frozen=True, slots=True)
class Reading:
    """A water level in metres at a time (UTC)."""

    time: datetime
    value: float

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Reading | None:
        """From an entry of GET /stations/{id}/data; None for an entry without a value."""
        value = raw.get("value")
        date = raw.get("eventDate")
        if value is None or not date:
            return None
        return cls(time=datetime.fromisoformat(str(date)), value=float(value))


class TideType(StrEnum):
    """High or low tide."""

    HIGH = "high"
    LOW = "low"


@dataclass(frozen=True, slots=True)
class Extreme:
    """A predicted high or low tide."""

    time: datetime
    height: float
    type: TideType

    def as_dict(self) -> dict[str, Any]:
        """For the tide sensor's attributes."""
        return {"time": self.time.isoformat(), "height": self.height, "type": self.type.value}


def classify_extremes(readings: Iterable[Reading]) -> list[Extreme]:
    """Label predicted highs and lows: the API gives only times and heights.

    Highs and lows alternate, so an extreme higher than its neighbour is a high.
    """
    ordered = sorted(readings, key=lambda reading: reading.time)
    if len(ordered) < 2:
        return []
    extremes = []
    for index, reading in enumerate(ordered):
        neighbour = ordered[index + 1] if index + 1 < len(ordered) else ordered[index - 1]
        kind = TideType.HIGH if reading.value > neighbour.value else TideType.LOW
        extremes.append(Extreme(time=reading.time, height=reading.value, type=kind))
    return extremes


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi, dlambda = phi2 - phi1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def nearest_stations(
    stations: Iterable[Station], latitude: float, longitude: float, limit: int
) -> list[tuple[Station, float]]:
    """The closest usable stations with their distance in km, nearest first."""
    ranked = sorted(
        (
            (station, distance_km(latitude, longitude, station.latitude, station.longitude))
            for station in stations
            if station.usable
        ),
        key=lambda pair: pair[1],
    )
    return ranked[:limit]
