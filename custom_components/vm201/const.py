"""Constants for the VM201 integration."""

from homeassistant.const import Platform

DOMAIN = "vm201"
DEFAULT_HTTP_PORT = 80
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
NAME_REFRESH_INTERVAL = 15
STORE_VERSION = 1
CONF_HTTP_PORT = "http_port"

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
]

LEGACY_NAME_UNIQUE_ID_SUFFIXES = tuple(
    [f"_relay_{index}_name" for index in range(1, 9)]
    + ["_input_1_name"]
    + [f"_timer_slot_{slot:02d}_name" for slot in range(1, 29)]
)

OBSOLETE_UNIQUE_ID_SUFFIXES = (
    "_tcp_link",
    "_sync_status",
    "_sync_ntp",
    "_ntp_tz_offset",
    "_active_timer_slot",
    "_ntp_server",
)
