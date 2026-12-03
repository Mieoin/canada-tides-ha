"""Constants for the Canada Tides integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "canada_tides"
NAME: Final = "Canada Tides"

#: Fisheries and Oceans Canada, Canadian Hydrographic Service (CHS): Integrated Water Level System API.
API_BASE: Final = "https://api-iwls.dfo-mpo.gc.ca/api/v1"
#: A station's public page (tide tables, datums), by its 5-digit code.
STATION_PAGE: Final = "https://www.tides.gc.ca/en/stations/{code}"
#: The CHS licence (clause 10) asks derivative products for this notice.
ATTRIBUTION: Final = (
    "Contains intellectual property (Data) of the Canadian Hydrographic Service of the Department of "
    "Fisheries and Oceans. Not to be used for navigation."
)
MANUFACTURER: Final = "Fisheries and Oceans Canada"

#: CHS allows up to 3 requests per second and 30 per minute from one address.
MIN_REQUEST_SPACING: Final = 0.4
REQUEST_TIMEOUT: Final = 30

#: Time series codes.
OBSERVED: Final = "wlo"
PREDICTED: Final = "wlp"
EXTREMES: Final = "wlp-hilo"

CONF_STATION: Final = "station"

UPDATE_INTERVAL: Final = timedelta(minutes=5)
#: How far back to look for the latest gauge reading; older than this, the gauge counts as silent.
OBSERVED_LOOKBACK: Final = timedelta(hours=1)
#: Predictions fetched around now (1-minute values), to match the latest reading's minute.
PREDICTED_BEFORE: Final = timedelta(hours=1)
PREDICTED_AFTER: Final = timedelta(minutes=10)
#: High and low tides kept: the last half day (for charts) and the coming week.
EXTREMES_BEFORE: Final = timedelta(hours=13)
EXTREMES_AFTER: Final = timedelta(days=7)
#: Predictions don't change; the list is refreshed this often to move the window forward.
EXTREMES_MAX_AGE: Final = timedelta(hours=6)

#: Config flow: how many stations to offer, and how many to check for a recent reading.
NEARBY_STATIONS: Final = 25
LIVE_CHECKS: Final = 5
