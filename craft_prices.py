"""League-scoped crafting quotes. No item text leaves the planner."""
from dataclasses import dataclass
import http.client
import json
import math
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode

import market


def category(name):
    if name.startswith("Omen of "):
        return "Ritual"
    if "Essence of " in name:
        return "Essences"
    if name.endswith((" Rib", " Jawbone", " Collarbone")):
        return "Abyss"
    if name.endswith(" Alloy"):
        return "Verisium"
    if name.startswith("Bloodvial of ") or name.endswith((" Hide", " Gold", " Iron")):
        return "Forgemarks"
    return "Currency"


@dataclass(frozen=True)
class Quotes:
    prices: dict
    rate: float | None
    status: str
    age_minutes: int | None = None

    def total(self, names):
        names = tuple(names)
        if all(k in self.prices for k in names):
            return math.fsum(self.prices[k] for k in names)
        return None

    def format(self, value):
        if value is None:
            return "—"
        if 0 < value < .001:
            return "<0.001 ex"
        return f"{value:,.3f}".rstrip("0").rstrip(".") + " ex"


def _decode(data):
    core = data["core"]
    rate = float(core["rates"]["exalted"])
    if not 0 < rate < 1e8:
        raise ValueError("Missing rate")
    names = {entry["id"]: entry["name"] for entry in [*core.get("items", []), *data.get("items", [])]}
    prices = {}
    for row in data["lines"]:
        name = names.get(row["id"])
        value = row.get("primaryValue")
        if name and isinstance(value, (float, int)) and 0 < value < 1e10:
            prices[name] = value * rate
    if not prices:
        raise ValueError("No prices")
    prices.update({"Divine Orb": rate, "Exalted Orb": 1.0})
    return prices, rate


class PriceBook:
    def __init__(self, league):
        self.league = league
        self._cache = {}
        self._retry_after = 0
        self._lock = threading.Lock()

    def _get(self, group, live):
        url = market.PREFIX + "exchange/current/overview?" + urlencode({"league": self.league, "type": group})
        old = self._cache.get(group)
        now = time.time()
        if not old:
            try:
                data, stamp = market.cached(url)
                stamp = float(stamp)
                if 0 <= now - stamp < 7 * 86400:
                    old = self._cache[group] = (*_decode(data), stamp, stamp + 300, "Cached")
            except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
                pass
        if live and now >= self._retry_after and (not old or now >= old[3]):
            try:
                raw, headers = market.request(url)
                values = _decode(json.loads(raw))
                age = re.search(r"max-age=(\d+)", headers.get("Cache-Control", ""))
                refresh = now + max(300, int(age[1]) if age else 0)
                return self._store(group, values, now, refresh)
            except HTTPError as exc:
                wait = str(exc.headers.get("Retry-After", "")) if exc.headers else ""
                self._retry_after = now + (max(60, int(wait)) if wait.isdigit() and len(wait) < 8 else 300)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError,
                    http.client.HTTPException):
                self._retry_after = now + 60
        return old

    def _store(self, group, values, now, refresh):
        self._cache[group] = (*values, now, refresh, "Live")
        return self._cache[group]

    def fetch(self, names, live=True):
        prices = {"Exalted Orb": 1.0}
        rate = None
        stamps, states = [], set()
        with self._lock:
            names = tuple(names)
            groups = dict.fromkeys(map(category, names))
            if any(m.endswith(" Necromancy") or m in {"Omen of Abyssal Echoes", "Omen of Light",
                    "Omen of the Sovereign"} for m in names):
                groups["Abyss"] = None
            for group in groups:
                entry = self._get(group, live)
                if entry:
                    values, exchange, stamp, due, state = entry
                    rate = rate or exchange
                    prices.update(values)
                    stamps.append(stamp)
                    states.add("Cached" if time.time() >= due else state)
        label = "No market data"
        if stamps:
            age = max(0, int((time.time() - min(stamps)) / 60))
            elapsed = f"{age}m" if age < 60 else f"{age//60}h"
            label = ("Live" if states == {"Live"} else "Cached") + " · " + elapsed + " ago"
        return Quotes(prices, rate, label, age if stamps else None)
