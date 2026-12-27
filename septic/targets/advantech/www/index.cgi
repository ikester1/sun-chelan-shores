#!/bin/sh
# Serve the monitor page/API through the router's authenticated web server.
AUTH=/opt/septic_monitor/www/.htpasswd
if [ ! -f "$AUTH" ] || [ "$(readlink "$AUTH")" != /etc/htpasswd ]; then
    printf 'Status: 403 Forbidden\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n\r\nRouter authentication unavailable.\n'
    exit 0
fi
exec /opt/septic_monitor/etc/run /opt/septic_monitor/targets/advantech/adapter.py cgi
