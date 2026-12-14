# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- README: install from the Marketplace by searching for *Canada Tides* (it is in the default catalog
  now); adding the repository by its link stays as a fallback.

## [0.1.1] - 2026-12-02

### Changed

- `hacs.json` declares the country (`CA`), as the Marketplace catalog asks of country-specific repositories.

## [0.1.0] - 2026-12-02

### Added

- Config flow listing the 25 stations nearest to the home location (distances measured locally), with
  the nearest gauge that reported in the last hour preselected; any station by its 5-digit code.
- Sensors, per what the station provides: water level, predicted water level, surge (observed minus
  predicted), tide (rising/falling, with the week's highs and lows as an attribute), next high and low
  tide with their heights.
- One shared, rate-limited client for all stations (CHS allows 3 requests/s and 30/min per address).
- English and French translations, diagnostics, brand icon.
