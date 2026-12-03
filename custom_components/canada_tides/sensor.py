"""Sensors for a tide or water level station."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER, STATION_PAGE
from .coordinator import CanadaTidesConfigEntry, TideCoordinator, TideData
from .models import Extreme, Station, TideType

RISING = "rising"
FALLING = "falling"

type Value = float | str | datetime | None


@dataclass(frozen=True, kw_only=True)
class TideSensorDescription(SensorEntityDescription):
    """A sensor, which stations have it, and how to read it from the coordinator's data."""

    exists_fn: Callable[[Station], bool]
    value_fn: Callable[[TideData, datetime], Value]
    attrs_fn: Callable[[TideData, datetime], dict[str, Any]] | None = None


def _level(**kwargs: Any) -> dict[str, Any]:
    """Settings shared by the water level sensors."""
    return {
        "native_unit_of_measurement": UnitOfLength.METERS,
        "device_class": SensorDeviceClass.DISTANCE,
        "state_class": SensorStateClass.MEASUREMENT,
        "suggested_display_precision": 2,
        **kwargs,
    }


def _trend(data: TideData, now: datetime) -> str | None:
    rising = data.rising(now)
    if rising is None:
        return None
    return RISING if rising else FALLING


def _time(extreme: Extreme | None) -> datetime | None:
    return extreme.time if extreme else None


def _height(extreme: Extreme | None) -> float | None:
    return extreme.height if extreme else None


def _observed_attrs(data: TideData, _now: datetime) -> dict[str, Any]:
    return {"observed_at": data.observation.time.isoformat() if data.observation else None}


def _predicted_attrs(data: TideData, _now: datetime) -> dict[str, Any]:
    return {"predicted_for": data.prediction.time.isoformat() if data.prediction else None}


def _extremes_attrs(data: TideData, _now: datetime) -> dict[str, Any]:
    return {"extremes": [extreme.as_dict() for extreme in data.extremes]}


SENSORS: tuple[TideSensorDescription, ...] = (
    TideSensorDescription(
        key="water_level",
        translation_key="water_level",
        exists_fn=lambda station: station.observed,
        value_fn=lambda data, _now: data.observation.value if data.observation else None,
        attrs_fn=_observed_attrs,
        **_level(),
    ),
    TideSensorDescription(
        key="predicted_water_level",
        translation_key="predicted_water_level",
        exists_fn=lambda station: station.predicted,
        value_fn=lambda data, _now: data.prediction.value if data.prediction else None,
        attrs_fn=_predicted_attrs,
        **_level(),
    ),
    TideSensorDescription(
        key="surge",
        translation_key="surge",
        exists_fn=lambda station: station.observed and station.predicted,
        value_fn=lambda data, _now: data.surge,
        **_level(),
    ),
    TideSensorDescription(
        key="tide",
        translation_key="tide",
        device_class=SensorDeviceClass.ENUM,
        options=[RISING, FALLING],
        exists_fn=lambda station: station.extremes,
        value_fn=_trend,
        attrs_fn=_extremes_attrs,
    ),
    TideSensorDescription(
        key="next_high_tide",
        translation_key="next_high_tide",
        device_class=SensorDeviceClass.TIMESTAMP,
        exists_fn=lambda station: station.extremes,
        value_fn=lambda data, now: _time(data.next_tide(TideType.HIGH, now)),
    ),
    TideSensorDescription(
        key="next_high_tide_height",
        translation_key="next_high_tide_height",
        exists_fn=lambda station: station.extremes,
        value_fn=lambda data, now: _height(data.next_tide(TideType.HIGH, now)),
        **_level(state_class=None),
    ),
    TideSensorDescription(
        key="next_low_tide",
        translation_key="next_low_tide",
        device_class=SensorDeviceClass.TIMESTAMP,
        exists_fn=lambda station: station.extremes,
        value_fn=lambda data, now: _time(data.next_tide(TideType.LOW, now)),
    ),
    TideSensorDescription(
        key="next_low_tide_height",
        translation_key="next_low_tide_height",
        exists_fn=lambda station: station.extremes,
        value_fn=lambda data, now: _height(data.next_tide(TideType.LOW, now)),
        **_level(state_class=None),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: CanadaTidesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors the station has data for."""
    coordinator = entry.runtime_data
    async_add_entities(
        TideSensor(coordinator, description) for description in SENSORS if description.exists_fn(coordinator.station)
    )


class TideSensor(CoordinatorEntity[TideCoordinator], SensorEntity):
    """A value from the station."""

    entity_description: TideSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: TideCoordinator, description: TideSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        station = coordinator.station
        self._attr_unique_id = f"{station.code}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, station.code)},
            name=station.name,
            manufacturer=MANUFACTURER,
            model="Water level station" if station.observed else "Tide prediction station",
            serial_number=station.code,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=STATION_PAGE.format(code=station.code),
        )

    @property
    def native_value(self) -> Value:
        """The value now."""
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())

    @property
    def available(self) -> bool:
        """Unavailable while the value is unknown (a silent gauge, no predictions yet)."""
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Times of the readings; the list of highs and lows on the tide sensor."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data, dt_util.utcnow())
