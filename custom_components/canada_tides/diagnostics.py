"""Diagnostics: the station and the latest data (all public; nothing about the home location)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import CanadaTidesConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: CanadaTidesConfigEntry) -> dict[str, Any]:
    """What the integration knows about its station."""
    coordinator = entry.runtime_data
    data = coordinator.data
    now = dt_util.utcnow()
    return {
        "station": coordinator.station.as_dict(),
        "last_update_success": coordinator.last_update_success,
        "observation": {"time": data.observation.time.isoformat(), "value": data.observation.value}
        if data.observation
        else None,
        "prediction": {"time": data.prediction.time.isoformat(), "value": data.prediction.value}
        if data.prediction
        else None,
        "surge": data.surge,
        "extremes": len(data.extremes),
        "upcoming_extremes": len(data.upcoming(now)),
        "extremes_updated": data.extremes_updated.isoformat() if data.extremes_updated else None,
    }
