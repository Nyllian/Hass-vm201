# Velleman VM201 — Home Assistant Integratie & Technische Blauwdruk

**Documentversie:** v1.0 (Productiespecificatie voor `pyvm201` & `custom_components/vm201`)  
**Auteur / Stijl:** JDCX — Architecting Excellence (`jdcx.be`)  
**Doelstelling:** Volledige, lokaal push-gestuurde aansturing en configuratie van de Velleman VM201 (8 uitgangen, 1 ingang, 28 timers, kanaal- & timernamen en SNTP/NTP-instellingen) binnen Home Assistant.

---

## 1. Architectuuroverzicht & Hybride Transportlaag

Om alle mogelijkheden van de **Velleman VM201** maximaal te benutten zonder tegen de beperkingen van één enkel protocol aan te lopen, gebruikt de oplossing een **hybride tweelaagse architectuur**:

1. **`pyvm201` (asynchrone Python-library):** Beheert de persistente binaire TCP-verbinding (standaard poort `9760`) voor realtime `local_push` statusupdates, authenticatie en kanaalnamen, gecombineerd met een geserialiseerde HTTP/CGI-adapter (poort `80`) voor configuratie van weektimers, namen en SNTP/NTP-instellingen.
2. **`custom_components/vm201` (Home Assistant Custom Integration):** Vertaalt de state machine en commando's naar native Home Assistant-entiteiten, `Store`-persistentie, events en services.

### 1.1 Binaire TCP-frames (`STX` / `ETX`)

Elke frame volgt het vaste formaat:

```text
[STX: 0x02] [SIZE: 1 byte] [CMD: 1 byte] [DATA: 0..n bytes] [CHECKSUM: 1 byte] [ETX: 0x03]
```

| Commando | Richting | Payload | Betekenis |
| :--- | :--- | :--- | :--- |
| `0x58` | Server -> Client | geen (`SIZE = 0x05`) | Authenticatie vereist (of mislukt na login) |
| `0x55` | Client -> Server | 9 bytes ASCII (`0x00`-padded) | Gebruikersnaam (`SIZE = 0x0E`) |
| `0x57` | Client -> Server | 9 bytes ASCII (`0x00`-padded) | Wachtwoord (`SIZE = 0x0E`) |
| `0x4C` | Server -> Client | geen (`SIZE = 0x05`) | Authenticatie geslaagd of niet vereist |
| `0x43` | Server -> Client | geen (`SIZE = 0x05`) | Server verbreekt verbinding |
| `0x4E` | Server -> Client | `1B bitmask` + `16B ASCII` (`0x00`-padded) | Kanaalnaam (bit 0 = relais 1 ... bit 7 = relais 8) |
| `0x52` | Client -> Server | geen (`SIZE = 0x05`) | Statusaanvraag / keepalive |
| `0x53` | Server -> Client | `relay_mask` (1B), `timer_mask` (1B), `input` (1B) | Realtime statuspush (`SIZE = 0x08`) |

### 1.2 Parser- en Protocolwaarborgen (Edge Cases)

* **Variabele `SIZE` bij `0x4E`:** Vertrouw niet blind op `SIZE` alleen. Valideer `expected_len = size + 1` en gebruik een fallback-scan tot `ETX (0x03)`.
* **Contextgevoelige auth-state-machine:**
  * `0x58` direct na `TCP CONNECT` -> `AUTH_REQUIRED`
  * `0x4C` direct na `TCP CONNECT` -> `AUTHENTICATED` (geen wachtwoord actief)
  * `0x4C` na `0x55` + `0x57` -> `AUTHENTICATED`
  * `0x58` of `0x43` na `0x55` + `0x57` -> `AUTH_FAILED` (stop reconnect-loop en raise `ConfigEntryAuthFailed`)
* **Auto-detectie checksum:** Detecteer bij het eerste ontvangen `0x58`- of `0x4C`-frame automatisch of de firmware twee's-complement (`(-sum(frame[:-2])) & 0xFF`) of som (`sum(frame[:-2]) & 0xFF`) hanteert en leg die variant vast voor de sessie.
* **Geserialiseerde HTTP-configuratie:** Gebruik HTTP Basic Auth met het administrator-account achter één `asyncio.Lock` (zodat de 10 Mbps Ethernet-stack geen parallelle POST-bursts krijgt) en stuur na elke schrijfoperatie direct `0x52` over TCP.

---

## 2. Domeinmodel (`pyvm201/models.py`)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


class ScheduleMask(StrEnum):
    DAY = "day"
    WEEKEND = "weekend"
    WORKING_DAYS = "working_days"
    EVERY_DAY = "every_day"
    EXCEPT_SUNDAY = "except_sunday"


class PulseUnit(StrEnum):
    SECONDS = "s"   # 1..99
    MINUTES = "m"   # 1..99
    HOURS = "h"     # 1..99


class TimerAction(StrEnum):
    ON = "on"
    OFF = "off"
    PULSE = "pulse"


@dataclass(slots=True)
class OutputChannel:
    index: int                   # 0..7 (relais 1..8)
    name: str                    # Max. 16 ASCII-tekens (0x00-padded op 0x4E)
    display_name: str = ""       # Vrije UTF-8 naam in Home Assistant Store
    is_on: bool = False
    timer_running: bool = False  # Bit uit 0x53 timer_mask


@dataclass(slots=True)
class InputChannel:
    name: str = "Input 1"        # Droog contact of 5..20 V AC/DC
    is_active: bool = False


@dataclass(slots=True)
class TimerProgram:
    slot: int                    # 1..28 (hardwarelimiet VM201)
    channel_index: int           # 0..7
    name: str                    # Persistent opgeslagen in HA Store
    enabled: bool = True
    schedule: ScheduleMask = ScheduleMask.EVERY_DAY
    weekday: int | None = None   # 0=Ma .. 6=Zo bij schedule == DAY
    hour: int = 0                # 0..23
    minute: int = 0              # 0..59
    action: TimerAction = TimerAction.ON
    pulse_duration: int = 1      # 1..99
    pulse_unit: PulseUnit = PulseUnit.SECONDS


@dataclass(slots=True)
class NtpSettings:
    enabled: bool = True
    server: str = "pool.ntp.org"
    timezone_offset_minutes: int = 60  # CET (+60), CEST (+120)
    dst_enabled: bool = True
    last_synced_iso: str | None = None


@dataclass(slots=True)
class Vm201State:
    outputs: list[OutputChannel] = field(
        default_factory=lambda: [OutputChannel(i, f"Relay {i + 1}") for i in range(8)]
    )
    input_channel: InputChannel = field(default_factory=InputChannel)
    timers: dict[int, TimerProgram] = field(default_factory=dict)
    ntp: NtpSettings = field(default_factory=NtpSettings)
    connected: bool = False
    auth_mode: Literal["none", "required", "failed"] = "none"
```

---

## 3. Productieklare Protocolclient (`pyvm201/client.py`)

Onderstaande kernimplementatie verzorgt framing, auto-checksum, authenticatie, `0x53`/`0x4E`-parsing, keepalive (`30 s`) en exponentiële backoff (`1 -> 2 -> 5 -> 15 -> 60 s`).

```python
from __future__ import annotations
import asyncio
from collections.abc import Callable
from .models import Vm201State

STX = 0x02
ETX = 0x03
CMD_AUTH_REQUIRED = 0x58
CMD_USERNAME = 0x55
CMD_PASSWORD = 0x57
CMD_AUTH_OK = 0x4C
CMD_DISCONNECT = 0x43
CMD_CHANNEL_NAME = 0x4E
CMD_STATUS_REQ = 0x52
CMD_STATUS_PUSH = 0x53


class Vm201AuthError(Exception):
    """Ongeldige TCP-inloggegevens voor VM201."""


def sanitize_ascii(value: str, length: int) -> bytes:
    cleaned = "".join(ch for ch in value if 0x20 <= ord(ch) <= 0x7E)[:length]
    return cleaned.encode("ascii").ljust(length, b"\x00")


def compute_checksum(body_without_etx: bytes, mode: str) -> int:
    total = sum(body_without_etx)
    return ((-total) & 0xFF) if mode == "twos" else (total & 0xFF)


def build_frame(cmd: int, payload: bytes = b"", mode: str = "twos") -> bytes:
    size = 4 + len(payload)  # STX + SIZE + CMD + PAYLOAD + CHECKSUM
    head = bytes([STX, size, cmd]) + payload
    chk = compute_checksum(head, mode)
    return head + bytes([chk, ETX])


class Vm201TcpClient:
    def __init__(
        self,
        host: str,
        port: int = 9760,
        username: str = "",
        password: str = "",
        on_state: Callable[[Vm201State, dict], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.on_state = on_state
        self.state = Vm201State()
        self._checksum_mode: str = "twos"
        self._checksum_locked: bool = False
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._stop = asyncio.Event()
        self._tx_lock = asyncio.Lock()

    def _detect_checksum(self, frame: bytes) -> None:
        if self._checksum_locked or len(frame) < 5:
            return
        body = frame[:-2]
        received = frame[-2]
        if received == ((-sum(body)) & 0xFF):
            self._checksum_mode = "twos"
            self._checksum_locked = True
        elif received == (sum(body) & 0xFF):
            self._checksum_mode = "sum"
            self._checksum_locked = True

    async def send(self, cmd: int, payload: bytes = b"") -> None:
        if self._writer is None:
            return
        frame = build_frame(cmd, payload, self._checksum_mode)
        async with self._tx_lock:
            self._writer.write(frame)
            await self._writer.drain()

    async def request_status(self) -> None:
        await self.send(CMD_STATUS_REQ)

    def _handle_frame(self, frame: bytes, auth_sent: bool) -> bool:
        self._detect_checksum(frame)
        cmd = frame[2]
        payload = frame[3:-2]

        if cmd == CMD_AUTH_REQUIRED:
            if auth_sent:
                self.state.auth_mode = "failed"
                raise Vm201AuthError("VM201 weigerde gebruikersnaam/wachtwoord.")
            self.state.auth_mode = "required"
            return False

        if cmd == CMD_DISCONNECT and auth_sent:
            self.state.auth_mode = "failed"
            raise Vm201AuthError("VM201 verbrak sessie na loginpoging.")

        if cmd == CMD_AUTH_OK:
            self.state.connected = True
            return True

        if cmd == CMD_CHANNEL_NAME and len(payload) >= 17:
            mask = payload[0]
            name = payload[1:17].split(b"\x00", 1)[0].decode("ascii", errors="replace").strip()
            for idx in range(8):
                if mask & (1 << idx):
                    self.state.outputs[idx].name = name or f"Relay {idx + 1}"
            if self.on_state:
                self.on_state(self.state, {"event": "vm201_channel_name_changed", "mask": mask, "name": name})

        elif cmd == CMD_STATUS_PUSH and len(payload) >= 3:
            relay_mask, timer_mask, inp = payload[0], payload[1], payload[2]
            changed_relays, changed_timers = [], []
            for idx in range(8):
                new_on = bool(relay_mask & (1 << idx))
                new_tm = bool(timer_mask & (1 << idx))
                if self.state.outputs[idx].is_on != new_on:
                    changed_relays.append(idx + 1)
                    self.state.outputs[idx].is_on = new_on
                if self.state.outputs[idx].timer_running != new_tm:
                    changed_timers.append(idx + 1)
                    self.state.outputs[idx].timer_running = new_tm
            new_inp = inp == 0x01
            inp_changed = self.state.input_channel.is_active != new_inp
            self.state.input_channel.is_active = new_inp
            if self.on_state:
                self.on_state(
                    self.state,
                    {
                        "event": "vm201_state_changed",
                        "changed_relays": changed_relays,
                        "changed_timers": changed_timers,
                        "input_active": new_inp,
                        "input_changed": inp_changed,
                    },
                )
        return True

    async def run_forever(self) -> None:
        delays = [1, 2, 5, 15, 60]
        attempt = 0
        while not self._stop.is_set():
            try:
                self._reader, self._writer = await asyncio.open_connection(self.host, self.port)
                attempt = 0
                auth_sent = False
                while not self._stop.is_set():
                    try:
                        chunk = await asyncio.wait_for(self._reader.readuntil(bytes([ETX])), timeout=30.0)
                    except asyncio.TimeoutError:
                        await self.request_status()
                        continue
                    start = chunk.find(bytes([STX]))
                    if start == -1:
                        continue
                    frame = chunk[start:]
                    ready = self._handle_frame(frame, auth_sent=auth_sent)
                    if not ready and not auth_sent:
                        auth_sent = True
                        await self.send(CMD_USERNAME, sanitize_ascii(self.username, 9))
                        await self.send(CMD_PASSWORD, sanitize_ascii(self.password, 9))
                    elif ready and frame[2] == CMD_AUTH_OK:
                        await self.request_status()
            except Vm201AuthError:
                self.state.connected = False
                raise
            except (OSError, asyncio.IncompleteReadError):
                self.state.connected = False
                wait_s = delays[min(attempt, len(delays) - 1)]
                attempt += 1
                await asyncio.sleep(wait_s)
            finally:
                if self._writer is not None:
                    self._writer.close()
                    await self._writer.wait_closed()
                    self._writer = None
```

---

## 4. Home Assistant Integratiestructuur (`custom_components/vm201/`)

```text
custom_components/vm201/
├── __init__.py          # Entry setup, client lifecycle, services & Store
├── manifest.json        # iot_class: "local_push", config_flow: true
├── config_flow.py       # Host, TCP-poort (9760), HTTP-poort (80), user, pass
├── const.py             # DOMAIN = "vm201", defaults, events & service names
├── coordinator.py       # Push-gestuurde state hub + reconnect + HA Store
├── entity.py            # Vm201BaseEntity met gedeelde DeviceInfo
├── switch.py            # 8 output-relais + 8 kanaaltimer-RUN + 28 timerslots
├── binary_sensor.py     # 1 fysieke ingang + 1 TCP-link (diagnostic)
├── text.py              # 8 outputnamen (<=16 ASCII), 1 inputnaam, 28 timernamen, NTP-server
├── number.py            # NTP timezone offset (-720..+840 min, stap 15)
├── select.py            # Actieve timerslot-selector (1..28)
├── button.py            # Forceer status-sync (0x52) & SNTP-sync nu
├── services.yaml        # Volledige schema's voor pulse, timer CRUD, namen, NTP & backup
└── translations/
    ├── en.json
    └── nl.json
```

### 4.1 `manifest.json`

```json
{
  "domain": "vm201",
  "name": "Velleman VM201",
  "codeowners": ["@jdcx"],
  "config_flow": true,
  "documentation": "https://jdcx.be",
  "iot_class": "local_push",
  "requirements": ["aiohttp>=3.9.0"],
  "version": "1.0.0"
}
```

### 4.2 Naamgeving (Twee-laags Synchronisatie)

* **8 Outputkanalen:** Hardwarenaam wordt gefilterd op printable ASCII (`0x20..0x7E`, max. 16 bytes) en via HTTP naar de kaart geschreven; bij ontvangst van `0x4E` werkt de coordinator de entiteit bij en vuurt `vm201_channel_name_changed`. Optionele UTF-8 `display_name` blijft bewaard in `.storage/vm201.<entry_id>.json`.
* **1 Inputkanaal:** Gesynchroniseerd met het I/O-configuratieformulier van de kaart en gespiegeld in `Store`.
* **28 Timerslots:** Volledig persistent opgeslagen in `Store` per slot `1..28`, gekoppeld aan `channel_index`, `schedule`, `weekday`, `hour`, `minute`, `action`, `pulse_duration` en `pulse_unit`.

---

## 5. Volledige Entiteitenmatrix

| Platform | Aantal | `unique_id`-patroon | Functie & Attributen |
| :--- | :--- | :--- | :--- |
| `switch` | 8 | `{entry_id}_relay_{1..8}` | Schakelt relais 1–8 (`12 A @ 30 V DC` / `16 A @ 230 V AC`). Attributen: `channel_index`, `hardware_name`, `timer_running`. |
| `switch` | 8 | `{entry_id}_channel_timer_{1..8}` | Zet timer-executie (`RUN` / pauze) per uitgangskanaal aan/uit (`timer_mask` uit `0x53`). |
| `switch` | 28 | `{entry_id}_timer_slot_{01..28}` | Enable/disable per timerslot (`disabled_by_default=True` voor lege slots). |
| `binary_sensor` | 1 | `{entry_id}_input_1` | Digitale ingang (`0x01` actief / `0x00` inactief), live via `0x53`. |
| `binary_sensor` | 1 | `{entry_id}_tcp_link` | `EntityCategory.DIAGNOSTIC`, `device_class: connectivity`. |
| `text` | 8 | `{entry_id}_relay_{1..8}_name` | `EntityCategory.CONFIG`, `native_max=16`, regex `^[\x20-\x7E]{0,16}$`. |
| `text` | 1 | `{entry_id}_input_1_name` | `EntityCategory.CONFIG`, label voor digitale ingang. |
| `text` | 28 | `{entry_id}_timer_slot_{01..28}_name` | `EntityCategory.CONFIG`, vrije UTF-8 naam voor timerslot `1..28`. |
| `text` | 1 | `{entry_id}_ntp_server` | `EntityCategory.CONFIG`, SNTP-hostnaam of IPv4-adres. |
| `number` | 1 | `{entry_id}_ntp_tz_offset` | `EntityCategory.CONFIG`, `-720` tot `+840` min, stap `15`. |
| `select` | 1 | `{entry_id}_active_timer_slot` | Selector `1..28` voor inspectie en snelle bewerking. |
| `button` | 2 | `{entry_id}_sync_status`, `{entry_id}_sync_ntp` | Stuurt direct `0x52` over TCP of forceert SNTP-sync via HTTP. |

---

## 6. Custom Services (`services.yaml`)

* **`vm201.pulse_channel`**: Stuurt getimede puls (`channel: 1..8`, `duration: 1..99`, `unit: s|m|h`).
* **`vm201.set_timer`**: Maakt of overschrijft slot `1..28` (`name`, `channel`, `enabled`, `schedule`, `weekday`, `time`, `action`, `pulse_duration`, `pulse_unit`).
* **`vm201.clear_timer`**: Wist slot `1..28` op de kaart en in `Store`.
* **`vm201.rename_channels`**: Hernoemt uitgangen `1..8` (automatisch ASCII-gefilterd op 16 bytes) en de ingang in één aanroep.
* **`vm201.configure_ntp`**: Configureert `enabled`, `server`, `timezone_offset_minutes` en `dst_enabled` en triggert SNTP-sync.
* **`vm201.export_backup` / `vm201.import_backup`**: Exporteert of herstelt kanaalnamen, alle 28 timers (inclusief HA-namen) en NTP-instellingen als JSON.
