"""Cross-platform fingerprints for guide sources and exact generated artifacts."""

import hashlib
import os
from pathlib import Path

TEXT_SOURCES = {".css", ".html", ".ini", ".json", ".md", ".py", ".svg", ".txt"}


def build_root(root):
    """Keep draft drawings and receipts out of the package build, even in child processes."""
    return (
        root / "build/preview" if os.environ.get("CHELAN_GUIDE_PREVIEW") == "1" else root / "build"
    )


def file_checksum(path):
    """Hash a file byte for byte, including published PDFs and native KiCad files."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_checksum(path):
    """Ignore CRLF only in known text inputs that the builders read as text."""
    if path.suffix.lower() not in TEXT_SOURCES:
        return file_checksum(path)
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def schematic_receipt_checksum(root, name):
    """Use normalized sources and exact build outputs in the combined receipt."""
    path = root / name
    if Path(name).parts[0] == "build":
        return file_checksum(path)
    return source_checksum(path)
