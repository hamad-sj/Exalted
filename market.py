"""Public GETs only, from the explicit sync command. Overlay uses cached data."""
import hashlib
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path

DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Exalted"
CACHE = DATA / "market"
ICONS = DATA / "icons"
AGENT = "Exalted/0.1 (+https://github.com/hamad-sj/Exalted/issues)"
DEFAULT_LEAGUE = "Conquerors of Wraeclast"
PREFIX = "https://poe.ninja/poe2/api/economy/"
ICON_HOSTS = {"assets.poe.ninja", "web.poecdn.com"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def validate(url, icon=False):
    parsed = urllib.parse.urlsplit(url)
    allowed = ICON_HOSTS if icon else {"poe.ninja"}
    if (parsed.scheme != "https" or parsed.netloc not in allowed
            or not parsed.path.startswith("/") or parsed.fragment
            or len(url) > 4096 or re.search(r"[\x00-\x20\\]", url)):
        raise ValueError("Unapproved download address")
    if not icon and not url.startswith(PREFIX):
        raise ValueError("Outside economy API")


def request(url, icon=False, etag=None):
    validate(url, icon)
    limit = 2_000_000 if icon else 12_000_000
    headers = {"User-Agent": AGENT}
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=12) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Oversized response")
        return data, response.headers


def cache_path(url):
    validate(url)
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".json")


def atomic(path, raw):
    tmp = path.with_suffix(".part")
    tmp.write_bytes(raw)
    tmp.replace(path)


def cached(url):
    obj = json.loads(cache_path(url).read_bytes())
    return obj["payload"], obj["fetched"]


def update(url):
    path = cache_path(url)
    now = time.time()
    try:
        old = json.loads(path.read_bytes())
    except (OSError, ValueError):
        old = {}
    if now < old.get("next", 0):
        return old["payload"]
    try:
        raw, headers = request(url, etag=old.get("etag"))
        data = json.loads(raw)
        if not isinstance(data.get("lines"), list) or not data["lines"]:
            raise ValueError("No listings")
        obj = {"payload": data, "etag": headers.get("ETag"), "fetched": now}
    except urllib.error.HTTPError as e:
        if e.code != 304 or not old:
            raise
        headers, obj = e.headers, old
    age = re.search(r"max-age=(\d+)", headers.get("Cache-Control", ""))
    obj["next"] = now + max(3600, int(age[1]) if age else 0)
    atomic(path, json.dumps(obj).encode())
    return obj["payload"]


def download_icon(entry):
    from PIL import Image
    url = entry["url"]
    validate(url, icon=True)
    if not re.fullmatch(r"[a-z0-9-]{1,175}\.webp", entry["file"]):
        raise ValueError("Invalid cache key")
    data, _ = request(url, icon=True)
    with Image.open(io.BytesIO(data), formats=["PNG", "WEBP"]) as icon:
        if max(icon.size) > 1024 or getattr(icon, "is_animated", False):
            raise ValueError("Invalid icon size or animation")
        icon.load()
    atomic(ICONS / entry["file"], data)


def league():
    try:
        selected = json.loads((DATA / "config.json").read_bytes()).get("league")
        if isinstance(selected, str) and selected.strip() and len(selected) <= 100:
            return selected
    except (ValueError, OSError):
        pass
    return DEFAULT_LEAGUE
