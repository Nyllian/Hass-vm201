<p align="center">
  <img src="logo.png" width="256" alt="Velleman VM201">
</p>

# Velleman VM201 for Home Assistant

Home Assistant custom integration for the Velleman VM201 Ethernet relay board.
The integration is designed around the device's verified HTML resources, stable
entity IDs, and independently refreshed device labels.

## Features

- Eight relay switches and eight timer-run switches.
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

1. Add this repository to HACS or copy `custom_components/vm201` to
   `config/custom_components`.
2. Restart Home Assistant.
3. Open **Settings > Devices & services**, choose **Add integration**, and select
   **Velleman VM201**.
4. Enter the VM201 host or base URL, optional HTTP port, and optional
   username/password.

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

The relay, timer, pulse, and timer-slot POST contracts are retained from the
previous integration for backward compatibility. Only the read paths `/names.html` and
`/cgi/status.cgi` are verified by the historical device client. Before relying
on writes, confirm the retained form contracts against the exact VM201 firmware:

- `/cgi-bin/output.cgi`
- `/cgi-bin/pulse.cgi`
- `/cgi-bin/timer.cgi`

The integration intentionally does not expose a name-editing service because no
verified write form was supplied.

## Migration from 0.1

Version 0.2 removes the obsolete output/input name entities. Removal is restricted
to exact historical unique-ID suffixes owned by the config entry. Relay, timer,
input, custom entity IDs, and user-provided names remain intact.

The 28 timerslot switches and their set/clear services remain for backward
compatibility. The NTP, free-form channel-name, and unverified backup surfaces
from 0.1 were removed from the Home Assistant UI. See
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

- Capture sanitized `Manage names`, timer-overview, and status responses from the
  target VM201 firmware.
- Verify relay, timer, and pulse POST forms.
- Confirm that timer-running bits are present in the status response.
- Validate the final entity names and migration on a Home Assistant test instance.

See [quality_scale.yaml](quality_scale.yaml) for implemented evidence, remaining
work, and justified exemptions. This custom integration does not claim official
Home Assistant Platinum certification.

## Safety

The VM201 controls mains-rated relays. Test automations with loads disconnected,
provide independent safety interlocks, and never expose its HTTP service to the
internet.
