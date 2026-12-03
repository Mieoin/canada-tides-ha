"""Data update coordinator for one station."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .api import IwlsClient, IwlsError
from .const import (
    DOMAIN,
    EXTREMES,
    EXTREMES_AFTER,
    EXTREMES_BEFORE,
    EXTREMES_MAX_AGE,
    OBSERVED,
    OBSERVED_LOOKBACK,
    PREDICTED,
    PREDICTED_AFTER,
    PREDICTED_BEFORE,
    UPDATE_INTERVAL,
)
from .models import Extreme, Reading, Station, TideType, classify_extremes

_LOGGER = logging.getLogger(__name__)

type CanadaTidesConfigEntry = ConfigEntry[TideCoordinator]

#: One client for all stations, so its request spacing covers them all (CHS rate limits by address).
CLIENT: HassKey[IwlsClient] = HassKey(DOMAIN)


def get_client(hass: HomeAssistant) -> IwlsClient:
    """The shared client."""
    if CLIENT not in hass.data:
        hass.data[CLIENT] = IwlsClient(async_get_clientsession(hass))
    return hass.data[CLIENT]


@dataclass(slots=True)
class TideData:
    """What the sensors show."""

    #: The gauge's latest reading (within the last hour).
    observation: Reading | None = None
    #: The predicted level for the current minute.
    prediction: Reading | None = None
    #: Observed minus predicted, at the latest reading's minute.
    surge: float | None = None
    #: Predicted highs and lows from half a day ago to a week ahead.
    extremes: list[Extreme] = field(default_factory=list)
    extremes_updated: datetime | None = None

    def upcoming(self, now: datetime) -> list[Extreme]:
        """Highs and lows still to come."""
        return [extreme for extreme in self.extremes if extreme.time > now]

    def next_tide(self, kind: TideType, now: datetime) -> Extreme | None:
        """The next high or low tide."""
        return next((extreme for extreme in self.upcoming(now) if extreme.type is kind), None)

    def rising(self, now: datetime) -> bool | None:
        """Whether the tide is coming in (the next extreme is a high)."""
        upcoming = self.upcoming(now)
        return upcoming[0].type is TideType.HIGH if upcoming else None


class TideCoordinator(DataUpdateCoordinator[TideData]):
    """Reads one station every five minutes."""

    config_entry: CanadaTidesConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: CanadaTidesConfigEntry, client: IwlsClient, station: Station
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {station.code}",
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.station = station

    async def _async_update_data(self) -> TideData:
        now = dt_util.utcnow()
        previous = self.data or TideData()
        data = TideData(extremes=previous.extremes, extremes_updated=previous.extremes_updated)
        errors: list[IwlsError] = []
        station = self.station

        if station.observed:
            try:
                observed = await self.client.readings(station.id, OBSERVED, now - OBSERVED_LOOKBACK, now)
            except IwlsError as err:
                errors.append(err)
            else:
                data.observation = observed[-1] if observed else None

        if station.predicted:
            try:
                predicted = await self.client.readings(
                    station.id, PREDICTED, now - PREDICTED_BEFORE, now + PREDICTED_AFTER
                )
            except IwlsError as err:
                errors.append(err)
            else:
                past = [reading for reading in predicted if reading.time <= now]
                data.prediction = past[-1] if past else None
                if data.observation:
                    match = next((p for p in predicted if p.time == data.observation.time), None)
                    if match:
                        data.surge = round(data.observation.value - match.value, 3)

        if station.extremes and self._extremes_stale(previous, now):
            try:
                found = await self.client.readings(station.id, EXTREMES, now - EXTREMES_BEFORE, now + EXTREMES_AFTER)
            except IwlsError as err:
                errors.append(err)
            else:
                extremes = classify_extremes(found)
                if extremes:
                    data.extremes, data.extremes_updated = extremes, now

        if errors:
            _LOGGER.debug("%s: %d request(s) failed: %s", station.code, len(errors), errors)
            if data.observation is None and data.prediction is None and not data.upcoming(now):
                raise UpdateFailed(f"No water level data for {station.name} ({station.code}): {errors[0]}")
        return data

    @staticmethod
    def _extremes_stale(previous: TideData, now: datetime) -> bool:
        if previous.extremes_updated is None or now - previous.extremes_updated >= EXTREMES_MAX_AGE:
            return True
        # A short list (the service had little to give): try again every time.
        return len(previous.upcoming(now)) < 4
