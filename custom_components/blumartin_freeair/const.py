"""Constants for the bluMartin freeAir integration."""

from datetime import timedelta

DOMAIN = "blumartin_freeair"

CONF_SERIAL_NO = "serial_no"
CONF_PASSWORD = "password"
CONF_LOCAL = "local"
CONF_PORT = "port"

DEFAULT_PORT = 80

# Cloud: the device uploads roughly every few minutes; do not hammer the cloud.
CLOUD_SCAN_INTERVAL = timedelta(minutes=5)
# Local: how often to check whether the device is still pushing data.
LOCAL_CHECK_INTERVAL = timedelta(minutes=1)
# Local: mark the unit unavailable after this long without a telegram.
LOCAL_STALE_AFTER = timedelta(minutes=15)

MANUFACTURER = "bluMartin"
MODEL = "freeAir 100"

# Operation modes the user may select (value sent to the device)
SELECTABLE_MODES = {
    "comfort": 1,
    "sleep": 2,
    "turbo": 3,
    "turbo_cool": 4,
}
