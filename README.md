# Power Aware Entity

Power Aware Entity is a Home Assistant helper integration for devices whose
network controller is powered through a separate switch. It combines one
physical power `switch` with one advanced `light` or `fan` and creates a proxy
entity in the target's domain.

The proxy cuts or restores power immediately through the switch. Advanced
controls such as brightness, color, fan percentage, presets, oscillation, and
direction continue to use the target integration's native protocol after the
device comes online.

## Behavior

```text
Power switch + Light target -> Power-aware Light
Power switch + Fan target   -> Power-aware Fan
```

- When power is off, the proxy is off.
- Turning on the proxy first enables the power switch.
- While the target starts, the proxy retains the latest desired state.
- Once the target is available, the latest complete desired state is applied.
- If the target misses the configured startup timeout, the proxy becomes
  unavailable. The default timeout is 60 seconds.
- A target that comes online late still receives the latest desired state and
  clears the fault.
- Turning off cuts power immediately and remembers the last useful advanced
  state for the next startup.
- An optional diagnostic sensor reports runtime health. Configuration values
  are intentionally not duplicated as sensor attributes.

## Supported targets

### Light

The proxy follows the target's color modes and exposes supported brightness,
color temperature, color, effects, flash, and transition controls.

### Fan

The proxy follows the target's supported features and exposes supported
percentage, preset mode, oscillation, and direction controls.

The target remains available as its original entity. The helper does not hide,
rename, or replace it in the Entity Registry.

## Installation

### Manual

1. Copy `custom_components/power_aware_entity` into your Home Assistant
   configuration's `custom_components` directory.
2. Restart Home Assistant.
3. Go to **Settings -> Devices & services -> Helpers -> Create helper**.
4. Select **Power Aware Entity**.

### HACS

Add this repository as a custom integration repository until it is available
in the default HACS catalog, then install **Power Aware Entity** and restart
Home Assistant.

## Configuration

The setup flow asks for:

- a `switch` that controls physical power;
- a `light` or `fan` target;
- a startup timeout from 1 to 600 seconds (default: 60 seconds);
- whether to create the optional diagnostic sensor.

The source entities are fixed for the lifetime of a helper. Timeout and
diagnostic settings can be changed through **Configure**. Recreate the helper
to choose different source entities.

## Diagnostic states

The optional diagnostic sensor uses these states:

- `off`
- `starting`
- `ready`
- `fault`
- `power_unavailable`
- `target_unavailable`

Its attributes contain runtime source states, current intent, pending-command
status, and fault details. Static configuration is kept in the config entry.

## Development

Python 3.13 or newer is recommended for local checks.

```bash
python -m pip install -e '.[dev]'
pytest
ruff check .
ruff format --check .
mypy custom_components/power_aware_entity
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines and
[SECURITY.md](SECURITY.md) for private vulnerability reporting guidance.
The tested delayed-report cases are listed in
[the power-cycle state transition matrix](docs/state-transition-matrix.md).

## License

This project is licensed under the terms in [LICENSE](LICENSE).
