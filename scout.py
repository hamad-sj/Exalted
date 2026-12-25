"""Supplementary public PoE2 Scout quotes. Only manual sync contacts Scout."""
import hashlib
import json
import math
import re
import time
from urllib.parse import quote

import market

PREFIX = "https://api.poe2scout.com/poe2/Leagues/"
MAX_AGE = 86400


def _url(league):
    if (not isinstance(league, str) or not 1 <= len(league) <= 100
            or not league.isprintable() or league in (".", "..") or "/" in league or "\\" in league):
        raise ValueError("Invalid league")
    return PREFIX + quote(league, safe="") + "/Items"


def _path(league):
    return market.CACHE / ("scout-" + hashlib.sha256(league.encode()).hexdigest() + ".json")


def _number(value):
    return (type(value) in (int, float) and 0 < value < 1e12 and math.isfinite(value))


def _text(value):
    return isinstance(value, str) and value.isprintable() and 0 < len(value.strip()) <= 120


def parse(items):
    """Use the same league snapshot for the Divine Orb exchange rate and items."""
    if not isinstance(items, list):
        raise ValueError("Invalid Scout response")
    rate = None
    rows = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        data = {k.replace("_", "").lower(): v for k, v in item.items()}
        value = data.get("currentprice")
        if not _number(value):
            continue
        name, kind = data.get("name"), data.get("type")
        if not name and (data.get("apiid") == "divine" or data.get("text") == "Divine Orb"):
            rate = value
        elif not data.get("apiid") and _text(name) and _text(kind):
            key = (name.strip(), kind.strip())
            rows[key] = min(value, rows.get(key, value))
    if not rate or not rows:
        raise ValueError("Incomplete Scout rates or uniques")
    return [(name, kind, v/rate) for (name, kind), v in rows.items() if v/rate < 1e8]


def read(league):
    try:
        data = json.loads(_path(league).read_bytes())
        if (data["league"] == league and 0 <= time.time()-data["at"] < MAX_AGE
                and isinstance(data["quotes"], list)):
            quotes = [(n, k, v) for n, k, v in data["quotes"]
                      if _text(n) and _text(k) and _number(v)]
            if quotes:
                return data["at"], quotes
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return 0, []


def refresh(league):
    url = _url(league)
    path = _path(league)
    at, cached = read(league)
    if cached:
        try:
            next_check = json.loads(path.read_bytes()).get("next", at + 3600)
            if time.time() < next_check:
                return len(cached)
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    raw, headers = market.request(url)
    rows = parse(json.loads(raw))
    if not rows:
        raise ValueError("No usable Scout prices")
    now = time.time()
    age = re.search(r"max-age=(\d+)", headers.get("Cache-Control", ""))
    expires = now + max(3600, int(age[1]) if age else 0)
    market.atomic(path, json.dumps(dict(league=league, at=now, next=expires, quotes=rows)).encode())
    return len(rows)
