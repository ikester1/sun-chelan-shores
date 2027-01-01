"""Inline shared presentation fragments; deployed pages need no external asset routes."""

from functools import lru_cache
from pathlib import Path


# Read immutable packaged markup once rather than duplicating subscriber rendering code.
@lru_cache(maxsize=1)
def phone_rows():
    return (Path(__file__).with_name("web") / "phone_rows.html").read_text(encoding="utf-8")


# Render only trusted packaged templates; callers choose paths, never browser input.
def render_page(path):
    from core.local_access import MONITOR_PORT, MONITOR_URL

    return (
        Path(path)
        .read_text(encoding="utf-8")
        .replace("<!-- subscriber-rows -->", phone_rows())
        .replace("__MONITOR_PORT__", str(MONITOR_PORT))
        .replace("__MONITOR_URL__", MONITOR_URL)
    )


GUIDES = {
    "user": "hoa-system-operating-manual.pdf",
    "installer": "monitor_service_guide.pdf",
    "administrator": "monitor_guide.pdf",
    "guest": "guest-handout.pdf",
    "maintainer": "software-maintainer-reference.pdf",
    "plumber": "plumber_hydraulic_guide.pdf",
    "electrical": "electrical_controller_reference_guide.pdf",
}


# Visitor page POST routes and the shared administration action each one requests.
VISITOR_ACTIONS = {
    "/api/visitor": "visitor_ping",
    "/api/self-text": "visitor_self_text",
    "/api/status": "visitor_status",
}


# Map a /guides/<file> request path to its guide name, or None.
def guide_name(path):
    return next((key for key, value in GUIDES.items() if path == "/guides/" + value), None)


# Only known packaged PDFs are downloadable; browser input never selects a filesystem path.
def guide_document(root, name):
    filename = GUIDES.get(name)
    if filename is None:
        raise ValueError("Unknown guide")
    choices = (
        root.parent / "guides" / filename,
        root / "docs/guides" / filename,
        root / "build/guides" / filename,
    )
    document = next((p for p in choices if p.is_file()), None)
    if document is None:
        raise FileNotFoundError("Guide unavailable; install the guide files")
    return document
