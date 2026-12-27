"""Static welcome illustration from production warning text, never a live phone."""

from html import escape
from textwrap import wrap
from core.sms_text import alarm_message, notification_text


# Render a compact Messages screen with the actual early advisory and configured station name.
def image(name):
    message = notification_text(alarm_message("lag_float", "raise"), name)
    lines = [line for paragraph in message.splitlines() for line in wrap(paragraph, width=22)]
    height = 520
    text = "".join(
        '<tspan x="18" y="%d">%s</tspan>' % (63 + 20 * i, escape(line))
        for i, line in enumerate(lines)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 %d" role="img" aria-label="Example early warning text message">'
        % height
        + '<rect x="1" y="1" width="238" height="%d" rx="16" fill="white" stroke="#71848b" stroke-width="2"/>'
        % (height - 2)
        + '<text x="120" y="24" text-anchor="middle" font-family="system-ui,sans-serif" font-size="13" fill="#193339">'
        + escape(name)
        + "</text>"
        + '<path d="M18 13l-6 7 6 7" fill="none" stroke="#1685e8" stroke-width="2"/>'
        + '<rect x="9" y="37" width="222" height="%d" rx="12" fill="#edf0f2"/>'
        % (19 + 20 * len(lines))
        + '<text font-family="DejaVu Sans Mono,Consolas,monospace" font-size="16" fill="#193339">'
        + text
        + "</text></svg>"
    )
