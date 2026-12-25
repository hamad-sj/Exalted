"""Shared version for the desktop app and its public data requests."""
from pathlib import Path

VERSION = Path(__file__).with_name("VERSION").read_text(encoding="ascii").strip()
TITLE = f"Exalted v{VERSION}"
