"""Known simulator pages and assets. The HTTP handler checks access before serving private pages."""

import math
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from core.web_pages import render_page

HTML = "text/html; charset=utf-8"
_WEB = Path(__file__).parent / "web"
_ROOT = Path(__file__).resolve().parents[2]
_SIMULATOR_PAGES = {
    "/welcome": "welcome.html",
    "/simulator": "dashboard.html",
    "/station": "simulator.html",
    "/phone": "phone.html",
    "/phone-launch": "phone-launch.html",
    "/simulator-launch": "simulator-launch.html",
}
_PUBLIC_FILES = {
    "/": ("ethernet.html", HTML),
    "/ethernet": ("ethernet.html", HTML),
    "/exchange": ("exchange.html", HTML),
    "/introduction.js": ("introduction.js", "application/javascript"),
    "/pairing-review.js": ("pairing-review.js", "text/javascript; charset=utf-8"),
    "/simulator-dialogs.css": ("simulator-dialogs.css", "text/css; charset=utf-8"),
    "/simulator-ui.js": ("simulator-ui.js", "text/javascript; charset=utf-8"),
    "/station-parts.js": ("station-parts.js", "text/javascript; charset=utf-8"),
}
_SERVICE_SECTIONS = {
    "setup",
    "pairing",
    "subscriptions",
    "plumber",
    "maintenance",
    "messages",
    "diagnostics",
    "identity",
    "equipment",
    "subscriber-test",
}


# Render only the simulator templates that receive the distribution label.
def simulator_page(path: str) -> str | None:
    filename = _SIMULATOR_PAGES.get(path)
    if filename is None:
        return None
    return render_page(_WEB / filename)


# Serve fixed public files without treating any part of the requested URL as a filename.
def public_file(path: str) -> tuple[str | bytes, str] | None:
    if path == "/system-overview.png":
        return (_ROOT / "docs/images/septic-system-overview.png").read_bytes(), "image/png"
    if path == "/getting-started":
        return (
            '<!doctype html><meta http-equiv=refresh content="0;url=/simulator"><a href="/simulator">Simulator</a>',
            HTML,
        )
    asset = _PUBLIC_FILES.get(path)
    if asset is None:
        return None
    filename, content_type = asset
    encoding = "utf-8" if path == "/introduction.js" else None
    return (_WEB / filename).read_text(encoding=encoding), content_type


# Shared visitor markup is served only when the simulated access point is available.
def visitor_page() -> str:
    return render_page(_ROOT / "core/web/visitor.html")


# Show the simulator's practice sign-in form without granting access to the protected page.
def sign_in_page() -> str:
    return (_WEB / "service.html").read_text()


# Add the simulator's pairing review link to the shared administration page.
def administration_page() -> str:
    page = render_page(_ROOT / "core/web/administration.html")
    page = page.replace(
        "<!-- pairing-review -->",
        '<p id="pairing-review-link" hidden><a href="/exchange?review=pairing" target="_blank" '
        'rel="noopener">View last pairing messages</a></p>',
    )
    return page.replace("</body>", '<script src="/pairing-review.js" defer></script></body>')


# Use the first nonblank value when a browser sends the same parameter more than once.
def query_value(url: str, name: str) -> str:
    return parse_qs(urlsplit(url).query).get(name, [""])[0]


# Use the panel formatter for a timer value within one day.
def interval_text(url: str) -> str:
    from targets.simulator.physical_system import display_interval

    value = float(query_value(url, "seconds"))
    if not math.isfinite(value) or not 0 <= value <= 86400:
        raise ValueError("Invalid timer interval")
    return display_interval(value, abbreviated=True, precise=True)


# Keep sign-in redirects inside the known sections of the local administration page.
def service_destination(url: str) -> str:
    requested = query_value(url, "next")
    section = requested if requested in _SERVICE_SECTIONS else "overview"
    return "/admin#" + section
