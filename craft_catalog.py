"""PoE2DB affix ranges. Only public class pages are requested, never an item."""
from dataclasses import dataclass
from functools import lru_cache
from html import unescape
import json
from pathlib import Path
import re
import urllib.request

import market

ARMOUR = {"gloves": "Gloves", "boots": "Boots", "helmet": "Helmets", "bodyarmour": "Body_Armours"}
OTHER = {"ring": "Rings", "amulet": "Amulets", "belt": "Belts", "quiver": "Quivers",
         "wand": "Wands", "staff": "Staves", "quarterstaff": "Quarterstaves", "sceptre": "Sceptres",
         "bow": "Bows", "crossbow": "Crossbows", "spear": "Spears", "focus": "Foci",
         "towershield": "Tower_Shields", "crestshield": "Crest_Shields", "targe": "Targes",
         "buckler": "Bucklers", "dagger": "Daggers", "flail": "Flails", "claw": "Claws"}
for hand in ("One", "Two"):
    for weapon in ("Sword", "Mace", "Axe"):
        OTHER[(hand+"hand"+weapon).lower()] = hand + "_Hand_" + weapon + "s"
DEFENCES = {"Armour": "str", "Evasion Rating": "dex", "Energy Shield": "int"}
SUFFIXES = ("str", "dex", "int", "str_dex", "str_int", "dex_int", "str_dex_int")
ALLOWED = set(OTHER.values()) | {base + "_" + suffix for base in ARMOUR.values() for suffix in SUFFIXES}
BUNDLED = Path(__file__).with_name("craft_pools.csv")
NUMBER = re.compile(r"\((\d+(?:\.\d+)?)[—–-](\d+(?:\.\d+)?)\)|(\d+(?:\.\d+)?)")


def kind(target):
    return target.kind.replace("-", "").lower()


def pool_name(target, properties):
    return class_pool(kind(target), properties)


def class_pool(key, properties):
    if key in ARMOUR:
        stats = "_".join(tag for name, tag in DEFENCES.items() if name in properties)
        return ARMOUR[key] + "_" + stats if stats else ""
    return OTHER.get(key, "")


def signature(line):
    return re.sub(r"[^a-z#%]", "", NUMBER.sub("#", line.lower()))


def bounds(line):
    return tuple((float(a or x), float(b or x)) for a, b, x in NUMBER.findall(line))


@dataclass(frozen=True)
class Tier:
    side: str
    family: str
    level: int
    keys: tuple
    limits: tuple
    source: str = "normal"

    def fits(self, line, exact=False):
        key = signature(line)
        if key not in self.keys:
            return False
        limits = self.limits[self.keys.index(key)]
        vals = bounds(line)
        return len(limits) == len(vals) and all(
            (not exact or lo <= val) and val <= hi for (lo, hi), (val, _) in zip(limits, vals))


def _plain(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())


def extract(html):
    """Decode the public JSON table, ignoring all script instructions and markup."""
    marker = re.search(r"new\s+ModsView\(\s*", html)
    if not marker:
        raise ValueError("No modifier table")
    obj = json.JSONDecoder().raw_decode(html, marker.end())[0]
    rows = []
    for section in ("normal", "essence", "perfect_essence", "desecrated", "bloodmark"):
        for mod in obj.get(section) or []:
            side = {"1": "P", "2": "S"}.get(str(mod.get("ModGenerationTypeID")))
            if not side or (section == "normal" and not int(mod.get("DropChance", 0))):
                continue
            lines = [_plain(x) for x in re.split(r"<br\s*/?>", mod["str"]) if _plain(x)]
            if not lines or not mod.get("ModFamilyList"):
                continue
            source = _plain(mod.get("Name", "")) if "essence" in section else section
            if section == "desecrated":
                source += ":" + _plain(mod.get("Name", "")).split("'")[0]
            if not source or len(source) > 80:
                continue
            rows.append(Tier(side, mod["ModFamilyList"][0], int(mod["Level"]),
                             tuple(map(signature, lines)), tuple(map(bounds, lines)), source))
    if not any(r.source == "normal" for r in rows):
        raise ValueError("Empty modifier pool")
    return tuple(dict.fromkeys(rows))


def pack(rows):
    """Compact factual index, grouped by family and effect signature."""
    groups = {}
    for r in rows:
        key = (r.side, r.family, "/".join(r.keys), r.source)
        ranges = "/".join(",".join(f"{a:g}-{b:g}" for a, b in line) for line in r.limits)
        groups.setdefault(key, []).append(f"{r.level}:{ranges}")
    return "".join("|".join((*key, " ".join(values))) + "\n" for key, values in groups.items())


def unpack(data):
    rows = []
    for line in data.splitlines():
        side, family, keys, source, levels = line.split("|")
        for tier in levels.split():
            level, values = tier.split(":")
            limits = tuple(tuple(tuple(map(float, pair.split("-"))) for pair in group.split(",")
                                 if pair) for group in values.split("/"))
            rows.append(Tier(side, family, int(level), tuple(keys.split("/")), limits, source))
    return tuple(rows)


@lru_cache(maxsize=64)
def bundled(slug):
    if slug not in ALLOWED:
        return ()
    prefix = slug + "|"
    with BUNDLED.open(encoding="utf-8") as stream:
        return unpack("".join(line[len(prefix):] for line in stream if line.startswith(prefix)))


@lru_cache(maxsize=64)
def get_pool(slug):
    if slug not in ALLOWED:
        return ()
    rows = bundled(slug)
    if rows:
        return rows
    path = market.DATA / ("pool-v1-" + slug + ".txt")
    if path.is_file() and path.stat().st_size < 1_000_000:
        try:
            cached = unpack(path.read_text(encoding="utf-8"))
            if cached:
                return cached
        except (OSError, ValueError):
            pass
    req = urllib.request.Request("https://poe2db.tw/us/" + slug, headers={"User-Agent": market.AGENT})
    with urllib.request.build_opener(market.NoRedirect()).open(req, timeout=8) as response:
        raw = response.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError("Oversized modifier table")
    rows = extract(raw.decode("utf-8"))
    try:
        market.atomic(path, pack(rows).encode("utf-8"))
    except OSError:
        pass
    return rows
