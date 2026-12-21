<p align="center">
  <img src="logo.png" width="256" alt="Velleman VM201">
</p>

# Velleman VM201 for Home Assistant

Home Assistant custom integration for the Velleman VM201 Ethernet relay board.
The integration is designed around the device's verified HTML resources, stable
entity IDs, and independently refreshed device labels.

## Features

- Eight relay switches and eight separately categorized timer-enable switches.
- Digital input with the VM201-provided label.
- Relay, timer, and input names read from `Manage names`.
- Manual **Namen vernieuwen** / **Refresh names** button.
- Automatic, coalesced name refresh every 15 minutes.
- Independent fast state polling.
- Stable config-entry and entity unique IDs.
- Safe migration of only identified legacy name entities.
- Shared Home Assistant `aiohttp` session, bounded timeouts, and reauthentication.
- English and Dutch UI translations.
- Redacted diagnostics and documented quality-scale status.
- Bundled `pyvm201` client: no PyPI package is required.

## Installation

### 1. Install with HACS

[HACS](https://www.hacs.xyz/docs/use/) must already be installed in Home
Assistant.

Use the My Home Assistant button below to open this repository directly in HACS:

[![Open Velleman VM201 in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Nyllian&repository=Hass-vm201&category=integration)

1. Select **Download** in HACS.
2. Restart Home Assistant. On Home Assistant OS or Supervised, use:

   ```bash
   ha core restart
   ```

   For Home Assistant Container, restart the container (for example,
   `docker restart homeassistant`) or use the container host.

<details>
<summary>Install the integration manually</summary>

1. Download the repository.
2. Copy `custom_components/vm201` to
   `config/custom_components/vm201` in Home Assistant.
3. Restart Home Assistant. On Home Assistant OS or Supervised, use:

   ```bash
   ha core restart
   ```

   For Home Assistant Container, restart the container (for example,
   `docker restart homeassistant`) or use the container host.

</details>

### 2. Add Velleman VM201 to Home Assistant

Use this My Home Assistant button:

[![Add Velleman VM201 to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=vm201)

<details>
<summary>Manual configuration steps</summary>

1. Open **[Settings > Devices & services](https://my.home-assistant.io/redirect/integrations/)**.
2. Select **Add integration** in the lower-right corner.
3. Search for **Velleman VM201** and select it.
4. Enter the VM201 host or base URL, optional HTTP port, and optional
   username/password.
5. Complete the setup.

</details>

## Name synchronization

The verified `GET /names.html` contract is parsed without using row order. The
complete eight-output and one-input mapping is validated before it is published.
Transient or malformed responses preserve the last valid labels.

On a valid change, the integration updates:

- the relay switch names;
- the corresponding timer switch names;
- the input sensor name;
- registered entities' `original_name` values.

It does not change `entity_id`, `unique_id`, or a user-defined `entity_entry.name`.

## Polling and refresh

- State: `GET /cgi/status.cgi`, default every 10 seconds, configurable from
  options with a five-second minimum.
- Names: `GET /names.html`, initially and every 15 minutes.
- Manual names: the config-category refresh button.

Refreshes are serialized to prevent overlapping name requests.

## Commands and firmware caveat

Relay and timer-enable controls reuse links discovered from the live status page.
On current VM201 firmware, these resolve to:

- relay: `GET /cgi/leds.cgi?led={0..7}`
- timer enable: `GET /cgi/timers.cgi?timer={0..7}`

Each command refreshes status first, returns immediately when already in the
requested state, toggles only when needed, and verifies the resulting status.
Timer edits discover the form action from `edit.html?row={0..27}`.

The integration intentionally does not expose pulse or name-editing services
because no verified write contract was supplied for those features.

## Migration from 0.1

Version 0.2 removes the obsolete output/input name entities. Removal is restricted
to exact historical unique-ID suffixes owned by the config entry. Relay, timer,
input, custom entity IDs, and user-provided names remain intact.

The 28 timerslot rows remain as their original switch entities, but are now
diagnostic, read-only, and disabled by default. Timer set and clear services
remain. The NTP, free-form channel-name, and unverified backup
surfaces from 0.1 were removed. See
[MIGRATION.md](MIGRATION.md) for details.

## Development

```bash
python -m pip install -e ".[test]"
python -m pytest -q
python -m compileall -q pyvm201 custom_components/vm201
python -m build
```

Parser fixtures live in `tests/fixtures` and do not contain credentials.

## Device verification still required

- Sanitized `Manage names`, timer-overview, and status fixtures were captured from
  the current VM201 firmware.
- Verify relay, timer-enable, and timer edit behavior after installation.
- Confirm that timer-running bits are present in the status response.
- Validate the final entity names and migration on a Home Assistant test instance.

See [quality_scale.yaml](quality_scale.yaml) for implemented evidence, remaining
work, and justified exemptions. This custom integration does not claim official
Home Assistant Platinum certification.

## Safety

The VM201 controls mains-rated relays. Test automations with loads disconnected,
provide independent safety interlocks, and never expose its HTTP service to the
internet.
