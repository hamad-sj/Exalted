"""Read public Mobalytics PoE2 builds. Never send clipboard text or run page scripts."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import parse_qsl, urlsplit

import market
from gear_score import compare

MAX_PAGE = 12_000_000
EXAMPLE = "https://mobalytics.gg/poe-2/builds/ulfhednar-duelist-league-starter?ws-ngf5-f7d82102-7e77-4a44-ad24-33b67e8ae7bf=activeVariantId%2C551936f2-1f6d-4ba6-b0da-5ba6fe751a9c"
TRADE = re.compile(
    r"https://(?:www\.)?(?:pathofexile2\.com/trade|pathofexile\.com/trade2)"
    r"/search/poe2/[\w%.-]+/[A-Za-z0-9_=-]+", re.ASCII)


@dataclass(frozen=True)
class Target:
    slot: str
    kind: str
    name: str
    unique: bool
    mods: tuple[str, ...]
    trade: str
    defences: tuple[str, ...] = ()
    level: int | None = None
    origins: tuple[str, ...] = ()


@dataclass(frozen=True)
class Build:
    url: str
    name: str
    variant: str
    items: tuple[Target, ...]


def validate_url(url):
    if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\x00-\x20\\\x7f]", url):
        raise ValueError("Invalid build address.")
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc not in ("mobalytics.gg", "www.mobalytics.gg")
            or not re.fullmatch(r"/poe-2/builds/[\w-]+/?", parts.path, re.ASCII)):
        raise ValueError("Paste an https://mobalytics.gg/poe-2/builds/… link.")
    variants = [v.split(",", 1)[1] for _, v in parse_qsl(parts.query)
                if v.startswith("activeVariantId,")]
    if len(variants) > 1 or (variants and not re.fullmatch(r"[\w-]{1,100}", variants[0])):
        raise ValueError("Invalid build variant.")
    return variants[0] if variants else None


def _text(value, limit=240):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _target(slot, kind, name, unique, mods, trade, defences=(), level=None, origins=()):
    if not all(isinstance(v, str) and _text(v) for v in (slot, kind, name)):
        raise ValueError("Invalid gear slot.")
    if not isinstance(mods, (list, tuple)) or len(mods) > 60:
        raise ValueError("Invalid modifier list.")
    link = trade if isinstance(trade, str) and len(trade) <= 8192 and TRADE.fullmatch(trade) else ""
    return Target(_text(slot, 50), _text(kind, 60), _text(name, 100), unique is True,
                  tuple(_text(m) for m in mods if _text(m)), link,
                  tuple(d for d in defences if d in ("Armour", "Evasion Rating", "Energy Shield")),
                  level if type(level) is int and 1 <= level <= 100 else None,
                  tuple(_text(tag, 60) for tag in origins))


def _equipment(equipment):
    for slot, value in equipment.items():
        if not isinstance(value, dict):
            continue
        for key, piece in (value.items() if slot in ("mainHand", "offHand") else [("", value)]):
            common = piece.get("commonItem") if isinstance(piece, dict) else None
            if not common or not common.get("name") or not common.get("itemClassSlug"):
                continue
            label = re.sub(r"(?=[A-Z0-9])", " ", slot).title()
            if key:
                label += " · " + re.sub(r"(?=[0-9])", " ", key).title()
            rows = [row for row in common.get("explicitDescriptions") or []
                    if isinstance(row, dict) and _text(row.get("description"))]
            stats = {row.get("name"): row.get("value") for row in common.get("stats") or []
                     if isinstance(row, dict)}
            level = str(stats.get("Item Level", ""))
            yield _target(label, common["itemClassSlug"], common["name"], common.get("isUnique"),
                          [row["description"] for row in rows], (common.get("poe2TradeRequest") or {}).get("url"),
                          stats, int(level) if level.isdigit() and len(level) <= 3 else None,
                          [", ".join(row.get("modifiers") or []) for row in rows])


def _document(state):
    queries = state["poe2State"]["apollo"]["graphqlV2"]["queries"]
    for query in queries:
        records = query.get("state", {}).get("data")
        for record in records if isinstance(records, list) else [records]:
            if isinstance(record, dict):
                docs = (record.get("game") or {}).get("documents") or {}
                doc = (docs.get("userGeneratedDocumentBySlug") or {}).get("data")
                if doc and "buildVariants" in (doc.get("data") or {}):
                    return doc
    raise ValueError("No public PoE2 build found. Check the link.")


def parse(html, url):
    selected = validate_url(url)
    marker = re.search(r"window\.__PRELOADED_STATE__\s*=\s*", html)
    if not marker:
        raise ValueError("No build data returned. Check that the guide is public.")
    try:
        doc = _document(json.JSONDecoder().raw_decode(html, marker.end())[0])
        build = doc["data"]
        variants = build["buildVariants"]["values"]
        titles = {v["id"]: _text(v.get("title"), 80) for section in doc.get("content") or []
                  for v in (section.get("data") or {}).get("childrenVariants") or []}
        wanted = selected or build.get("previewVariantId")
        variant = next((v for v in variants if v["id"] == wanted), None)
        if not variant:
            if selected:
                raise ValueError("This variant is unavailable. Copy a fresh link with the variant selected.")
            variant = variants[0]
        items = tuple(_equipment(variant.get("equipment") or {}))
        if not items:
            raise ValueError("This variant has no equipped items. Select a different build stage.")
        return Build(url, _text(build["name"], 120), titles.get(variant["id"]) or variant["id"], items)
    except (AttributeError, TypeError, IndexError, KeyError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("Unrecognized Mobalytics build data.") from exc


def import_build(url, path):
    validate_url(url)
    # Send only the public slug. Variant selection happens locally across all variants.
    request = urllib.request.Request("https://mobalytics.gg" + urlsplit(url).path.rstrip("/"),
                                     headers={"User-Agent": market.AGENT, "Accept": "text/html"})
    with urllib.request.build_opener(market.NoRedirect()).open(request, timeout=15) as response:
        raw = response.read(MAX_PAGE + 1)
    if len(raw) > MAX_PAGE:
        raise ValueError("Build page too large.")
    build = parse(raw.decode("utf-8"), url)
    market.atomic(path, json.dumps(asdict(build)).encode())
    return build


def load(path: Path):
    try:
        with path.open("rb") as stream:
            data = json.loads(stream.read(1_000_000))
        validate_url(data["url"])
        items = tuple(_target(**row) for row in data["items"])
        if items:
            return Build(data["url"], _text(data["name"], 120), _text(data["variant"], 80), items)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError):
        pass
    return None


def _class(name):
    key = re.sub("[^a-z0-9]", "", name.lower()).replace("handed", "hand")
    if key not in ("boots", "gloves", "staff", "focus"):
        key = key.removesuffix("s")
    return {"bodyarmour": "bodyarmor", "stave": "staff",
            "quarterstave": "quarterstaff", "focuse": "focus", "towershield": "shield",
            "utilityflask": "charm",
            "sceptre": "scepter"}.get(key, key)


def targets(build, item):
    matches = [t for t in build.items if _class(t.kind) == _class(item.item_class)]
    return sorted(matches, key=lambda t: (t.name != item.name and t.name != item.base_type,
                                         -compare(item, t).score if t.mods else 1))
