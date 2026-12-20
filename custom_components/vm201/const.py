"""Constants for the VM201 integration."""

from homeassistant.const import Platform

DOMAIN = "vm201"
DEFAULT_TCP_PORT = 9760
DEFAULT_HTTP_PORT = 80
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.TEXT,
]
STORE_VERSION = 1
EVENT_STATE_CHANGED = "vm201_state_changed"
EVENT_CHANNEL_NAME_CHANGED = "vm201_channel_name_changed"
CONF_TCP_PORT = "tcp_port"
CONF_HTTP_PORT = "http_port"

