"""Config flow: pick a station, the nearest live gauge first."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from .api import IwlsClient, IwlsError
from .const import CONF_STATION, DOMAIN, LIVE_CHECKS, NEARBY_STATIONS, OBSERVED, OBSERVED_LOOKBACK
from .coordinator import get_client
from .models import Station, nearest_stations

_LOGGER = logging.getLogger(__name__)

#: Option labels are built here, so they carry their own words (English and French).
LABELS = {
    "en": {"both": "gauge and tide predictions", "gauge": "gauge only", "tides": "tide predictions only"},
    "fr": {"both": "marégraphe et prédictions", "gauge": "marégraphe seulement", "tides": "prédictions seulement"},
}


def _kind(station: Station) -> str:
    if station.observed and (station.predicted or station.extremes):
        return "both"
    return "gauge" if station.observed else "tides"


async def _has_recent_reading(client: IwlsClient, station: Station, now: datetime) -> bool:
    try:
        return bool(await client.readings(station.id, OBSERVED, now - OBSERVED_LOOKBACK, now))
    except IwlsError:
        return False


class CanadaTidesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a station."""

    VERSION = 1

    def __init__(self) -> None:
        self._stations: dict[str, Station] = {}
        self._default_code: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Offer the stations nearest to the home location."""
        client = get_client(self.hass)
        if not self._stations:
            try:
                self._stations = {station.code: station for station in await client.stations()}
            except IwlsError as err:
                _LOGGER.warning("Could not list the stations: %s", err)
                return self.async_abort(reason="cannot_connect")

        errors: dict[str, str] = {}
        if user_input is not None:
            wanted = str(user_input[CONF_STATION]).strip()
            station = self._stations.get(wanted) or self._stations.get(wanted.zfill(5))
            if station is None or not station.usable:
                errors[CONF_STATION] = "unknown_station"
            else:
                await self.async_set_unique_id(station.code)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=station.name, data={CONF_STATION: station.as_dict()})

        nearby = nearest_stations(
            self._stations.values(), self.hass.config.latitude, self.hass.config.longitude, NEARBY_STATIONS
        )
        if not nearby:
            return self.async_abort(reason="no_stations")
        labels = LABELS.get(self.hass.config.language.split("-")[0], LABELS["en"])
        options = [
            SelectOptionDict(
                value=station.code, label=f"{station.name} ({station.code}), {km:.1f} km: {labels[_kind(station)]}"
            )
            for station, km in nearby
        ]
        if self._default_code is None:
            self._default_code = await self._default(client, [station for station, _km in nearby])
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_STATION, default=self._default_code): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, custom_value=True)
                    )
                }
            ),
            errors=errors,
        )

    @staticmethod
    async def _default(client: IwlsClient, nearby: list[Station]) -> str:
        """The nearest gauge with a reading in the last hour; else the nearest station with tide times."""
        now = dt_util.utcnow()
        gauges = [station for station in nearby if station.observed][:LIVE_CHECKS]
        for station in gauges:
            if await _has_recent_reading(client, station, now):
                return station.code
        return next((station for station in nearby if station.extremes), nearby[0]).code
