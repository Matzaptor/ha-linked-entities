# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-29

### Added

- A repair when a member or sensor of a link no longer exists.
- Downloadable diagnostics for each link.

## [0.5.3] - 2026-12-28

### Changed

- The install steps search for the integration in the Marketplace, now that it is in the default list.
- No change in the integration code.

## [0.5.2] - 2026-12-26

### Changed

- The minimum Home Assistant version is 2026.11.0 instead of 2026.12.2.

## [0.5.1] - 2026-12-26

### Changed

- Releases now ship `linked_entities.zip`, which is what gets downloaded on install and update.
- Added a security policy, a changelog and templates for issues and pull requests.
- No change in the integration code.

## [0.5.0] - 2026-12-14

### Changed

- The pause switch is optional. New links have none and are always active; links made earlier keep their switch until the option is turned off.

## [0.4.0] - 2026-12-14

### Added

- Inverted entities: members kept in the opposite state of the others.

## [0.3.0] - 2026-12-14

### Added

- Sensors which turn the members on and off.
- Time during which the sensors are ignored after a manual change.

## [0.2.0] - 2026-12-14

### Added

- Reference entity, whose state the others take when a paused link is resumed.
- Light turn-on settings: brightness, and a color temperature or a color.

## [0.1.0] - 2026-12-14

### Added

- First release: a helper which keeps the on/off state of two or more switches, lights, fans and input booleans in sync, with a switch to pause each link.

[Unreleased]: https://github.com/Matzaptor/ha-linked-entities/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.5.3...v1.0.0
[0.5.3]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Matzaptor/ha-linked-entities/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Matzaptor/ha-linked-entities/releases/tag/v0.1.0
