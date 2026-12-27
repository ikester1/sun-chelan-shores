"""Simulator import path for the shared R1 plug model in core/lakeside_r1.py.

physical_system.py keeps this import so the introduction history, which
fingerprints that file's bytes, stays valid. New code imports from core.
"""

from core.lakeside_r1 import R1Plug  # noqa: F401
