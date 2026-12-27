"""Permanent local connection identity, independent of site, role and credentials."""

from urllib.parse import urlsplit

WIFI_SSID = "Septic Monitor"
MONITOR_URL = "http://192.168.1.1:8080/"
# The listener binds what the sticker prints; configuration only turns it on.
MONITOR_ADDRESS = urlsplit(MONITOR_URL).hostname
MONITOR_PORT = urlsplit(MONITOR_URL).port
