"""Stations, readings, high/low labelling and distances."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.canada_tides.models import (
    Extreme,
    Reading,
    Station,
    TideType,
    classify_extremes,
    distance_km,
    nearest_stations,
)

from .conftest import HOME, STATIONS, station

T0 = datetime(2026, 7, 1, tzinfo=UTC)


def test_station_from_api_and_flags() -> None:
    harbour = station("90001")
    assert harbour == Station(
        "s-harbour", "90001", "Harbour Gauge", 47.0, -60.05, True, frozenset({"wlo", "wlp", "wlp-hilo"})
    )
    assert harbour.observed and harbour.predicted and harbour.extremes and harbour.usable
    # No longer operating: its old gauge series doesn't count, its predictions do.
    wharf = station("90002")
    assert not wharf.observed and wharf.predicted and wharf.usable
    basin = station("90003")
    assert basin.observed and not basin.predicted and not basin.extremes and basin.usable
    assert not station("90005").usable


def test_station_from_api_defaults() -> None:
    raw = {"id": 7, "code": "12345", "latitude": "45.5", "longitude": -63, "timeSeries": [{"code": "wlo"}, {}]}
    parsed = Station.from_api(raw)
    assert parsed == Station("7", "12345", "12345", 45.5, -63.0, False, frozenset({"wlo"}))
    assert Station.from_api({**raw, "timeSeries": None}).time_series == frozenset()


def test_station_round_trip() -> None:
    for raw in STATIONS[:-1]:
        original = Station.from_api(raw)
        assert Station.from_dict(original.as_dict()) == original
    assert station("90001").as_dict()["time_series"] == ["wlo", "wlp", "wlp-hilo"]


def test_reading_from_api() -> None:
    assert Reading.from_api({"eventDate": "2026-07-01T12:00:00Z", "value": 1.5}) == Reading(
        datetime(2026, 7, 1, 12, tzinfo=UTC), 1.5
    )
    assert Reading.from_api({"eventDate": "2026-07-01T12:00:00Z", "value": None}) is None
    assert Reading.from_api({"value": 1.0}) is None


def _readings(*values: float) -> list[Reading]:
    return [Reading(T0 + timedelta(hours=6 * i), value) for i, value in enumerate(values)]


def test_classify_extremes() -> None:
    # Given out of order: sorted first. Mixed tides: a lower high is still higher than its neighbouring lows.
    found = classify_extremes(reversed(_readings(1.0, 4.0, 2.5, 3.0, 0.5)))
    assert [(e.type, e.height) for e in found] == [
        (TideType.LOW, 1.0),
        (TideType.HIGH, 4.0),
        (TideType.LOW, 2.5),
        (TideType.HIGH, 3.0),
        (TideType.LOW, 0.5),
    ]
    assert found[0].time == T0
    # The last one is compared with the one before it.
    assert [e.type for e in classify_extremes(_readings(4.0, 1.0))] == [TideType.HIGH, TideType.LOW]
    assert classify_extremes(_readings(1.0)) == []
    assert classify_extremes([]) == []


def test_extreme_as_dict() -> None:
    assert Extreme(T0, 4.2, TideType.HIGH).as_dict() == {
        "time": "2026-07-01T00:00:00+00:00",
        "height": 4.2,
        "type": "high",
    }


def test_distance() -> None:
    assert distance_km(0, 0, 0, 0) == 0
    # One degree of latitude is about 111 km.
    assert round(distance_km(45, -63, 46, -63)) == 111


def test_nearest_stations() -> None:
    stations = [Station.from_api(raw) for raw in STATIONS[:-1]]
    found = nearest_stations(stations, *HOME, limit=4)
    # Nothing Here (closest) has no usable data.
    assert [(s.code, round(km, 1)) for s, km in found] == [
        ("90002", 3.8),
        ("90001", 5.6),
        ("90003", 11.4),
        ("00777", 21.3),
    ]
    assert len(nearest_stations(stations, *HOME, limit=10)) == 5
