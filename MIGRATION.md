# Migration notes

## v0.1 and v0.2 to v0.3

- The integration domain remains `vm201`.
- Relay unique IDs remain `{entry_id}_relay_{1..8}`.
- Timer-run entity IDs remain stable while unique IDs migrate from
  `{entry_id}_channel_timer_{1..8}` to `{entry_id}_relay_{1..8}_timer`.
- Input unique ID remains `{entry_id}_input_1`.
- Existing entity IDs and user customizations are not regenerated.
- Legacy name entities are removed only when their config entry and exact unique
  IDs are matched:
  - `{entry_id}_relay_{1..8}_name`
  - `{entry_id}_input_1_name`
  - `{entry_id}_timer_slot_{01..28}_name`
- The obsolete `tcp_port` config key is removed.
- Relay, timer, and input labels are sourced from VM201 `Manage names`.
- The 28 legacy timer-slot switches retain their entity and unique IDs. They
  move to Diagnostisch, become read-only, and default to disabled for new entries.
- Timer-slot set and clear services remain for compatibility.
- NTP and free-form name-writing surfaces are removed because their device forms
  were not verified.

The older `velleman_vm201` repository prototype used a different integration
domain and cannot be automatically migrated across Home Assistant domains. A
new config entry may be required if that prototype was installed. Existing
0.1 `vm201` entries migrate automatically to config entry version 2.

## Rollback

The previous 0.1 code remains in Git history. A rollback must also account for
entity-registry removals; restore from a Home Assistant backup if the removed
name entities are required.
