# Power-cycle state transition matrix

Power Aware Entity treats Home Assistant as the source of actual power and
target states. Desired state and the latest requested power command are kept
separately so delayed protocol reports cannot overwrite newer user intent.

## Target report timing

| Test scenario | State when OFF is requested | State when ON is requested | Later report | Expected diagnostic | Expected proxy |
| --- | --- | --- | --- | --- | --- |
| `target_never_unavailable` | `on` | `on` | none | `ready` | `on` |
| `target_unavailable_before_reopen` | becomes `unavailable` | `unavailable` | `on` | `starting -> ready` | remembered state, then actual `on` |
| `target_unavailable_after_reopen` | remains stale `on` | stale `on` | `unavailable -> on` | `ready -> starting -> ready` | remains desired `on` |
| `target_off_after_reopen` | remains stale `on` | stale `on` | `off` | `ready` | desired `on`; target command is reapplied |
| `target_unavailable_before_timeout` | becomes `unavailable` | `unavailable` | none | `starting -> fault` | `unavailable` after timeout |
| `target_unavailable_after_timeout` | remains stale `on` | stale `on` | `unavailable`, no recovery | `ready -> starting -> fault` | `unavailable` after timeout |

## Power report timing

| Power report sequence | Required behavior |
| --- | --- |
| `off -> on` reported normally | Apply the latest target state after power is on. |
| `off` is reported before a rapid reopen | Send `turn_on` and start a new power-cycle generation. |
| `off` is reported after the reopen request | Preserve ON intent; a later actual `on` report belongs to the new cycle. |
| No intermediate `off` report | Still send `turn_off` followed by `turn_on`; never trust the stale `on` report as proof that no command is needed. |

Every startup timeout is tagged with its power-cycle generation. A timeout from
an older cycle cannot mark a newer cycle faulty.
