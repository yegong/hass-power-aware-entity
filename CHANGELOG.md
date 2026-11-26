# Changelog

All notable changes to this project are documented here. The format follows
Keep a Changelog and releases use Semantic Versioning.

## [Unreleased]

### Fixed

- Keep rapid power-off/power-on commands ordered even while source state
  reports are delayed.
- Read actual power and target states directly from Home Assistant instead of
  allowing a duplicated internal snapshot to become stale.
- Reapply the latest target intent when an old `off` report arrives after a
  new power cycle has started.
- Keep only one mutually exclusive Light color descriptor when desired state
  is merged or restored.
- Publish `ready` or `fault` diagnostic transitions even when a deferred target
  command is rejected.

## [0.1.0] - 2026-11-26

### Added

- Power-aware Light and Fan proxy helpers.
- Deferred advanced controls while a target starts.
- Configurable startup fault timeout with a 60-second default.
- Optional runtime diagnostic sensor.
- English source strings and Simplified Chinese translation.
