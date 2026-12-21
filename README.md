# Velleman VM201 for Home Assistant

Local, push-driven control of a Velleman VM201 Ethernet relay board from Home
Assistant. The project contains:

- `pyvm201`: asynchronous binary TCP and serialized HTTP/CGI clients;
- `custom_components/vm201`: a Home Assistant integration with config flow,
  eight relays, timer controls, the physical input, names, NTP settings, and
  backup services.

## Features

- Persistent TCP connection on port 9760 with live `local_push` updates.
- Username/password authentication with checksum auto-detection.
- Keepalive, automatic reconnect with capped backoff, and authentication errors.
- Eight relays, eight per-channel timer controls, and 28 timer slots.
- Digital input and connection diagnostics.
- Channel and timer names plus NTP configuration.
- JSON backup and restore through Home Assistant services.

## Important firmware note

The supplied VM201 design specifies the binary framing but does not document
the exact CGI endpoint or form-field names used by each firmware release. The
HTTP adapter exposes central defaults in `Vm201HttpEndpoints`; verify these
against a real board before enabling write operations. Invalid HTTP responses
are surfaced instead of being treated as successful.

## Python library

```bash
python -m pip install .
```

```python
from pyvm201 import Vm201TcpClient

client = Vm201TcpClient("192.168.1.50", username="admin", password="secret")
await client.run_forever()
```

## Home Assistant

1. Install the integration through HACS, or copy `custom_components/vm201` into
   Home Assistant's `config/custom_components` directory.
2. Restart Home Assistant.
3. Add **Velleman VM201** through Settings > Devices & services.

The required `pyvm201` code is bundled with the integration, so no PyPI package
installation or external Python dependency registration is needed.

The integration stores HA-specific names, timer programs, and NTP settings in
Home Assistant's `.storage` area.

## Services

| Service | Purpose |
| --- | --- |
| `vm201.pulse_channel` | Pulse an output for 1-99 seconds, minutes, or hours. |
| `vm201.set_timer` | Create or replace one of 28 timer slots. |
| `vm201.clear_timer` | Clear a timer slot. |
| `vm201.rename_channels` | Rename one or more outputs and the input. |
| `vm201.configure_ntp` | Configure and synchronize SNTP. |
| `vm201.export_backup` | Return VM201 configuration as response data. |
| `vm201.import_backup` | Restore configuration from a mapping. |

When more than one VM201 config entry exists, supply `entry_id` to a service.

## Development

```bash
python -m pip install -e ".[test]"
pytest
python -m compileall pyvm201 custom_components/vm201
```

## Safety

The VM201 controls mains-rated relays. Test all automations with the load
disconnected, verify interlocks, and do not expose either the VM201 HTTP or TCP
ports to the internet.

