"""The Canada Tides integration: tides and water levels from Fisheries and Oceans Canada."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_STATION
from .coordinator import CanadaTidesConfigEntry, TideCoordinator, get_client
from .models import Station

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: CanadaTidesConfigEntry) -> bool:
    """Set up a station."""
    station = Station.from_dict(entry.data[CONF_STATION])
    coordinator = TideCoordinator(hass, entry, get_client(hass), station)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CanadaTidesConfigEntry) -> bool:
    """Unload a station."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
