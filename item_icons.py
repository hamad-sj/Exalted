"""Reuse Exalt Eye item art without importing code or recognition templates."""
import json
from pathlib import Path

import market


def source_icons(folder=None):
    """Index approved references only. Match both display name and full CDN URL."""
    project = Path(__file__).resolve().parent
    candidates = [Path(folder)] if folder is not None else [
        project.parent / name / "icons"
        for name in ("exalt-eye-main", "Exalt Eye", "exalt-eye")
    ]
    sources = {}
    for directory in candidates:
        manifest = directory / "manifest.json"
        try:
            if (directory.is_symlink() or directory.is_junction()
                    or manifest.is_symlink() or not manifest.is_file()):
                continue
            with manifest.open("rb") as f:
                raw = f.read(8_000_001)
            if len(raw) > 8_000_000:
                continue
            doc = json.loads(raw)
        except (ValueError, OSError, RecursionError):
            continue
        items = doc.get("items") if isinstance(doc, dict) else None
        if not isinstance(items, dict) or len(items) > 6000:
            continue
        for key, entry in items.items():
            if not isinstance(entry, dict):
                continue
            name, url = entry.get("name", key), entry.get("url")
            if not isinstance(name, str) or not isinstance(url, str):
                continue
            try:
                market.validate(url, icon=True)
                path = market.icon_path(directory, entry.get("file"))
            except ValueError:
                continue
            sources.setdefault((name, url), (directory, path.name))
    return sources


def strip(manifest, league, rows, pitch):
    """Transparent image column aligned to Tk text baselines, or None."""
    from PIL import Image
    if not manifest or manifest.get("league") != league or not rows:
        return None
    by_name = {}
    for key, entry in manifest["items"].items():
        name = entry.get("name", key).casefold()
        by_name.setdefault(name, entry["file"])
    result = Image.new("RGBA", (pitch + 5, pitch * len(rows)))
    found = False
    for row, name in enumerate(rows):
        filename = by_name.get(name.casefold()) if name else None
        if not filename:
            continue
        try:
            _, art = market.read_icon(market.ICONS, filename)
            art.thumbnail((pitch - 1, pitch - 1), Image.Resampling.LANCZOS)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            continue
        result.alpha_composite(art, ((pitch - art.width) // 2,
                                    row * pitch + (pitch - art.height) // 2))
        found = True
    return result if found else None
