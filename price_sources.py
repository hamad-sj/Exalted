"""Local poe.ninja price snapshots and currency conversion."""
from __future__ import annotations
import market
import scout
import math
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

class TradeUnavailable(Exception):
    pass


def _http_json(url, timeout=None):
    return market.cached(url)

# --------------------------------------------------------------------------
# poe.ninja aggregated prices
# --------------------------------------------------------------------------

# Exchange categories verified to return lines for the current league.
EXCHANGE_CATEGORIES = [
    "Currency", "Fragments", "Runes", "Essences", "Expedition", "Ritual",
    "UncutGems", "SoulCores", "Idols", "Breach", "Delirium", "Abyss",
    # Verisium/alloys/crests/starlit ore (Expedition tab contents;
    # verified live 2026-12-19: 24 priced items with icons). The
    # Expedition category itself only prices flux + logbooks.
    "Verisium",
    # Conquerors of Wraeclast league resources (verified live
    # 2026-12-20: 17 priced items with icons — Sanguar
    # Resin/Thread/Oil, Crimson/Scarlet/Vermilion tiers,
    # Bloodvials, Raw Bloodstone). Pierre's inventory stacks
    # were unlabeled and Ctrl+E showed no price without it.
    "Forgemarks",
]
UNIQUE_CATEGORIES = [
    "UniqueWeapons", "UniqueArmours", "UniqueAccessories",
    "UniqueFlasks", "UniqueJewels", "UniqueCharms",
    "UniqueSanctumRelics",
    # Tablets are priced in the stash overviews (verified live
    # 2026-12-19): UniqueTablets = 9 unique tablets by name;
    # PrecursorTablets = regular tablet bases by type (variants
    # collapsed to cheapest by the unique-price logic below).
    "UniqueTablets", "PrecursorTablets",
]


@dataclass
class NinjaPrices:
    league: str
    rates: dict = field(default_factory=dict)      # currency -> units per Divine
    by_name: dict = field(default_factory=dict)    # lower name -> (divine value, category)
    categories: dict = field(default_factory=dict) # category -> [(name, divine value)]
    fetched_at: float = 0.0
    ritual_at: float = 0.0
    unique_quotes: list = field(default_factory=list)  # (name, base, divine price)

    scout_prices: dict = field(default_factory=dict)
    scout_at: float = 0
    unique_count: int = 0

    def lookup(self, name: str) -> float | None:
        hit = self.by_name.get(name.strip().lower())
        return hit[0] if hit else None

    def to_exalted(self, divine: float) -> float:
        return divine * self.rates.get("exalted", 0) if self.rates.get("exalted") else 0.0

def price_age_text(fetched_at: float, now: float | None = None) -> str:
    """'just now' / '3 min old' / '1.2 h old' for panel footers."""
    if not fetched_at:
        return "not fetched yet"
    age = max(0.0, (now or time.time()) - fetched_at)
    if age < 45:
        return "just now"
    if age < 120:
        return f"{age:.0f}s old"
    if age < 3600:
        return f"{age / 60:.0f} min old"
    return f"{age / 3600:.1f} h old"


class NinjaClient:
    def __init__(self, league, ttl_seconds=3600):
        self.league = league
        self._cache = None
        self._lock = threading.Lock()

    def age_text(self):
        return price_age_text(self._cache.fetched_at if self._cache else 0)

    def refresh(self):
        return self.prices(force=True), True

    def prices(self, force=False):
        with self._lock:
            if (force or self._cache is None
                    or (self._cache.scout_prices and time.time()-self._cache.scout_at >= scout.MAX_AGE)):
                return self._prices_locked()
            return self._cache

    def _prices_locked(self):
        fetched = {}
        ritual_at = 0.0
        stamps = []
        for kind, cats, endpoint in [
                ("exchange", EXCHANGE_CATEGORIES, "exchange/current/overview"),
                ("stash", UNIQUE_CATEGORIES, "stash/current/item/overview")]:
            for cat in cats:
                query = urllib.parse.urlencode({"league": self.league, "type": cat})
                try:
                    data, timestamp = market.cached(market.PREFIX + endpoint + "?" + query)
                    fetched[kind, cat] = data
                    stamps.append(timestamp)
                    if cat == "Ritual":
                        ritual_at = timestamp
                except (OSError, ValueError, TypeError, KeyError):
                    continue
        fetched_at = min(stamps, default=0)
        out = NinjaPrices(league=self.league, fetched_at=fetched_at, ritual_at=ritual_at)
        for cat in EXCHANGE_CATEGORIES:
            data = fetched.get(("exchange", cat))
            if data is None:
                continue
            core = data.get("core", {})
            if core.get("rates"):
                out.rates.update({k: float(v) for k, v in core["rates"].items()})
            # Full item list is top-level "items" (id -> display
            # name, e.g. "alch" -> "Orb of Alchemy", "vaal" ->
            # "Vaal Orb"); core.items only has divine/exalted/chaos.
            # Ignoring it left all basic currency "no poe.ninja
            # price" despite priced lines (2026-12-19).
            names = {i["id"]: i["name"]
                     for i in data.get("items", []) + core.get("items", [])}
            # Most exchange lines only have a slug id ("omen-of-light");
            # title-casing it recovers the display name reliably enough.
            def slug_name(slug: str) -> str:
                # Uncut gems: slug "uncut-skill-gem-18" must become the
                # display/icon name "Uncut Skill Gem (Level 18)" or the
                # stash scan's price lookup by icon name misses.
                m = re.fullmatch(r"uncut-(skill|spirit|support)-gem-(\d+)",
                                 slug)
                if m:
                    return (f"Uncut {m.group(1).capitalize()} Gem "
                            f"(Level {m.group(2)})")
                small = {"of", "the", "to", "and"}
                # Possessives lose their apostrophe in slugs
                # ("medveds-crest..." -> "Medved's Crest...", matching
                # the icon/display name or price lookup misses).
                possessive = {"jewellers": "Jeweller's",
                              "medveds": "Medved's", "olroths": "Olroth's",
                              "uhtreds": "Uhtred's", "voranas": "Vorana's",
                              "runefathers": "Runefather's",
                              "runebinders": "Runebinder's"}
                return " ".join(possessive.get(w, w if w in small
                                               else w.capitalize())
                                for w in slug.split("-"))
            rows = []
            for line in data.get("lines", []):
                name = names.get(line.get("id")) or slug_name(line.get("id", ""))
                value = line.get("primaryValue")
                if name and value is not None:
                    rows.append((name, float(value)))
                    if cat == "Ritual" and name.startswith("Omen of "):
                        out.by_name[name.lower()] = (float(value), cat)
                    else:
                        out.by_name.setdefault(name.lower(), (float(value), cat))
            if rows:
                out.categories[cat] = sorted(rows, key=lambda r: -r[1])
        for cat in UNIQUE_CATEGORIES:
            data = fetched.get(("stash", cat))
            if data is None:
                continue
            rows = []
            for line in data.get("lines", []):
                name, value = line.get("name"), line.get("primaryValue")
                if isinstance(name, str) and name and value is not None:
                    try:
                        value = float(value)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if not math.isfinite(value) or value <= 0 or line.get("listingCount") == 0:
                        continue
                    rows.append((name, value))
                    if (cat in {"UniqueWeapons", "UniqueArmours", "UniqueAccessories"}
                            and isinstance(line.get("baseType"), str)
                            and not line.get("corrupted")):
                        out.unique_quotes.append((name, line["baseType"], float(value)))
                    # Keep the cheapest variant as the headline price.
                    prev = out.by_name.get(name.lower())
                    if prev is None or float(value) < prev[0]:
                        out.by_name[name.lower()] = (float(value), cat)
            if rows:
                out.categories[cat] = sorted(rows, key=lambda r: -r[1])
        out.unique_count = sum(cat.startswith("Unique") for _, cat in out.by_name.values())
        # Keep source, age and normalized name separate. Do not feed Scout into
        # icon pricing, automatic loot tracking, or the fixed Ritual watchlist.
        out.scout_at, extra = scout.read(self.league)
        seen = {name.replace("’", "'").casefold() for name in out.by_name}
        for name, kind, value in extra:
            key = name.replace("’", "'").casefold()
            if key not in seen:
                out.scout_prices[key] = min(value, out.scout_prices.get(key, value))
                out.unique_quotes.append((name, kind, value))
        if not out.by_name and not out.scout_prices:
            if self._cache is not None and not self._cache.scout_prices:
                return self._cache  # stale prices beat no prices
            raise TradeUnavailable("No prices cached. Run Sync.cmd first.")
        self._cache = out
        return out

def format_price(divine: float | None, rates: dict) -> str:
    """Human price, Pierre's rule (base currency = Divine Orb):
    >= 1 div -> divines; else >= 1 chaos worth -> chaos; else exalted.
    rates = units per Divine ({"exalted": ~305, "chaos": ~21}).
    Precision: div 2 decimals, chaos/ex whole >= 10, 1 decimal < 10.
    Used everywhere: labels, stash/screen summaries, price check,
    category panels, loot session, totals."""
    if divine is None:
        return "?"
    if divine >= 1:
        if divine >= 100:
            return f"{divine:.0f} div"
        text = f"{divine:.2f}".rstrip("0").rstrip(".")
        return f"{text} div"
    chaos = divine * rates.get("chaos", 0)
    if chaos >= 1:
        return f"{chaos:.0f} chaos" if chaos >= 10 else f"{chaos:.1f} chaos"
    ex = divine * rates.get("exalted", 0)
    if ex >= 10:
        return f"{ex:.0f} ex"
    if ex >= 0.95:
        return f"{ex:.1f} ex"
    if ex >= 0.01:
        return f"{ex:.2f} ex"
    return "<0.01 ex"


def format_total_price(divine: float | None, rates: dict) -> str:
    """Total-worth format: like format_price, but sub-divine totals
    also show the exalted equivalent.

    Screenshot 2026-12-20 (Expedition tab): pills 6.1+7.6+9.7+3.0 ex
    and 1.9+7.8 chaos summed to "Stash: 12 chaos" — arithmetically
    right (1 chaos ~= 13 ex at ~334 ex / 25.3 chaos per div, so the
    26.4 ex of pills is only ~2 chaos), but it read as wrong next to
    ex-denominated pills bigger than the total. Showing both
    ("12 chaos \u00b7 154 ex") makes the conversion checkable at a
    glance. >= 1 div stays div-only; < 1 chaos stays ex-only."""
    text = format_price(divine, rates)
    if divine is None or divine >= 1:
        return text
    chaos = divine * rates.get("chaos", 0)
    ex = divine * rates.get("exalted", 0)
    if chaos >= 1 and ex >= 10:
        return f"{text} \u00b7 {ex:.0f} ex"
    return text
