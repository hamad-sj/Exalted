"""Compare a copied item with recent local sale records. No network or clipboard access."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
import re
from statistics import median

import market
from price_sources import format_price

WINDOW = timedelta(days=7)
UNITS = {"divine": "div", "chaos": "chaos", "exalted": "ex"}
NUMBER = re.compile(r"\d+(?:\.\d+)?")
MAX_BYTES = 8_000_000


@dataclass(frozen=True)
class Sale:
    name: str
    level: int
    amount: float
    unit: str
    when: datetime
    score: float
    manual: bool


def snapshot(item):
    """Save only comparison fields, excluding copied notes and raw clipboard data."""
    return dict(baseType=item.base_type, rarity=item.rarity, name=item.name,
                ilvl=item.item_level, corrupted=item.corrupted, mirrored=item.mirrored,
                specialMods=item.special_mods,
                sockets=[{} for _ in item.sockets.split()],
                explicitMods=item.explicit_mods, implicitMods=item.implicit_mods,
                runeMods=item.socket_mods, enchantMods=item.enchant_mods,
                properties=[dict(name=k, values=[[v, 0]]) for k, v in item.gear_properties.items()])


def _rolls(lines):
    if not isinstance(lines, list) or len(lines) > 40:
        raise ValueError
    result = {}
    for line in lines:
        if isinstance(line, dict):
            line = line["description"]
        if not isinstance(line, str) or not line.strip() or len(line) > 300:
            raise ValueError
        line = " ".join(line.lower().split())
        result.setdefault(NUMBER.sub("#", line), []).extend(map(float, NUMBER.findall(line)))
    return result


def _similarity(a, b, *, strict=False):
    keys = a.keys() | b.keys()
    if not keys:
        return 1.
    total = 0.
    for key in keys:
        if key not in a or key not in b or len(a[key]) != len(b[key]):
            if strict or "skill" in key or "movement speed" in key or "projectile" in key:
                return 0.
            continue
        score = 1.
        for x, y in zip(a[key], b[key]):
            if x != y and (min(x, y) <= 3 or "level of" in key):
                return 0.
            score = min(score, min(x, y) / max(x, y, 1) if x != y else 1.)
        if score < .75:
            return 0.
        total += score
    return total / len(keys)


def _properties(data):
    lines = []
    for prop in data.get("properties", []):
        name = prop["name"].lower()
        if name in {"physical damage", "elemental damage", "chaos damage", "armour",
                    "evasion rating", "energy shield", "critical hit chance",
                    "attacks per second", "block chance", "spirit"}:
            lines.append(name + " " + ", ".join(v[0] for v in prop["values"]))
    return _rolls(lines)


def match(target, other):
    if other.get("identified") is False or other["rarity"] != target["rarity"]:
        return 0.
    base = other["baseType"].casefold().strip()
    name = target["baseType"].casefold()
    # Ctrl+C includes affixes in a magic item's name. A feed may supply the bare base.
    if base != name and not (target["rarity"] == "Magic" and base and
                             f" {name.split(' of ')[0]}".endswith(" " + base)):
        return 0.
    if (other.get("corrupted", False) != target["corrupted"]
            or len(other.get("sockets", [])) != len(target["sockets"])
            or type(other["ilvl"]) is not int
            or abs(other["ilvl"] - target["ilvl"]) > 5):
        return 0.
    if (other.get("bondedMods") or other.get("mirrored", False) != target["mirrored"]
            or sorted(other.get("specialMods", [])) != sorted(target["specialMods"])
            or any(isinstance(m, dict) and m.get("flags") for m in other["explicitMods"])):
        return 0.
    attached = min(_similarity(_rolls(target[group]), _rolls(other.get(group, [])), strict=True)
                   for group in ("runeMods", "implicitMods", "enchantMods"))
    if attached < .85:
        return 0.
    stats = _similarity(_properties(target), _properties(other), strict=True)
    if stats < .8:
        return 0.
    mods = _similarity(_rolls(target["explicitMods"]), _rolls(other["explicitMods"]))
    return min(stats, mods, attached)


def read_events(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return []
    if len(raw) > MAX_BYTES:
        raise ValueError
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("events"), list):
        raise ValueError
    return obj["events"]


def record_sale(item, league, folder, entry, now=None):
    """Explicit confirmation of a single completed sale at the entered local time."""
    now = now or datetime.now(timezone.utc)
    if item.unidentified or not item.item_level or not item.explicit_mods:
        raise ValueError("An identified item with level and modifiers is required.")
    try:
        amount, unit, date, clock = entry.lower().split()
        amount = float(amount)
        currency = {v: k for k, v in UNITS.items()}[unit]
        sold = datetime.strptime(date + " " + clock, "%Y-%m-%d %H:%M").astimezone(timezone.utc)
        if not .0001 <= amount <= 1e9 or not timedelta(0) <= now - sold <= WINDOW:
            raise ValueError
    except (KeyError, ValueError, OverflowError, OSError):
        raise ValueError("Use a positive price and a local sale time in the last 7 days.") from None
    path = folder / "recorded_sales.json"
    try:
        events = read_events(path)
        if any(not isinstance(e, dict) or "event_id" not in e for e in events):
            raise ValueError
    except (ValueError, RecursionError):
        raise ValueError("Cannot update recorded_sales.json. Check the file.") from None
    event_id = f"{league}/{item.display_name}/{sold.isoformat()}"
    if any(e["event_id"] == event_id for e in events):
        raise ValueError("A sale for this item and minute is already recorded.")
    events.append(dict(event_id=event_id, league=league, game="poe2",
                       sold_at=sold.isoformat(), detection_method="user_confirmed",
                       price=dict(amount=amount, currency=currency), item=dict(json=snapshot(item))))
    raw = json.dumps(dict(events=events)).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("Archive recorded_sales.json before adding more sales.")
    folder.mkdir(parents=True, exist_ok=True)
    market.atomic(path, raw)


def comparable_sales(item, league, sources, now):
    target = snapshot(item)
    if item.unidentified or not item.item_level or not item.explicit_mods:
        return []
    matches = []
    ids, records = set(), set()
    for events, manual in sources:
        methods = {"user_confirmed"} if manual else {"trade_history", "trade_history_backfill"}
        for event in events:
            try:
                if (event["game"] != "poe2" or event["league"] != league or
                        event.get("status", "sold") != "sold" or
                        event["detection_method"] not in methods):
                    continue
                eid = event["event_id"]
                if not isinstance(eid, str) or not eid.strip() or eid in ids:
                    continue
                when = datetime.fromisoformat(event["sold_at"])
                if when.tzinfo is None or not timedelta(0) <= now - when <= WINDOW:
                    continue
                amount, unit = event["price"]["amount"], event["price"]["currency"]
                if type(amount) not in (int, float) or not .0001 <= amount <= 1e9 or unit not in UNITS:
                    continue
                data = event["item"]["json"]
                score = match(target, data)
                if score < .70:
                    continue
                name = data.get("name") or data["baseType"]
                if (not isinstance(name, str) or not name.isprintable() or len(name) > 120
                        or any(0xD800 <= ord(c) <= 0xDFFF for c in name)):
                    continue
                identity = (name, when.replace(second=0, microsecond=0), amount, unit)
                if identity in records:
                    continue
                ids.add(eid)
                records.add(identity)
                matches.append(Sale(name, data["ilvl"], amount, unit, when, score, manual))
            except (ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError):
                continue
    return sorted(matches, key=lambda s: s.when, reverse=True)[:20]


def estimate(sales, rates):
    if len(sales) < 3:
        return "Unavailable", "Insufficient data"
    units = {s.unit for s in sales}
    if len(units) == 1:
        values = [s.amount for s in sales]
        price = f"{median(values):.4g} {UNITS[sales[0].unit]}"
    else:
        ratios = {**rates, "divine": 1}
        if any(not math.isfinite(ratios.get(u, 0)) or ratios.get(u, 0) <= 0
               for u in units | {"chaos", "exalted"}):
            return "Unavailable", "Missing exchange rates"
        values = [s.amount / ratios[s.unit] for s in sales]
        price = format_price(median(values), ratios)
    # Descriptive confidence, never a calibrated probability.
    spread = max(values) / min(values)
    similarity = median(s.score for s in sales)
    confidence = "Low"
    if len(values) >= 5 and spread <= 2 and similarity >= .8:
        confidence = "Moderate"
    if len(values) >= 10 and spread <= 1.4 and similarity >= .9:
        confidence = "High"
    return price, confidence


def panel(item, league, rates, folder, now=None):
    now = now or datetime.now(timezone.utc)
    sources, warnings = [], []
    for filename, manual in (("sales.json", False), ("recorded_sales.json", True)):
        try:
            sources.append((read_events(folder / filename), manual))
        except (OSError, ValueError, RecursionError):
            warnings.append(f"Could not read {filename}.")
    sales = comparable_sales(item, league, sources, now)
    price, confidence = estimate(sales, rates)
    summary = "Market value   " + ("≈ " if price != "Unavailable" else "") + price
    lines = [summary, f"Confidence     {confidence}", "",
             f"Local sales  ·  Last 7 days  ·  {league}"]
    if sales:
        lines.extend(["", "Item                         iLvl    Paid          Sold (local)   Source"])
        for s in sales:
            paid = f"{s.amount:g} {UNITS[s.unit]}"
            lines.append(f"{s.name[:27]:28} {s.level:>4}    {paid:12}  "
                         f"{s.when.astimezone():%d %b %H:%M}   "
                         f"{'Manual' if s.manual else 'Import'}")
    if item.unidentified or not item.item_level or not item.explicit_mods:
        lines.append("Need an identified item with level and modifiers.")
    elif len(sales) < 3:
        lines.append(f"Found {len(sales)} of 3 required comparable sales.")
    if not any(rows for rows, _ in sources):
        lines.append("Record completed trades or add a sales.json export.")
        lines.append(r"%LOCALAPPDATA%\Exalted\sales.json")
    if len({s.unit for s in sales}) > 1:
        lines.append("Mixed currencies use cached exchange rates.")
    lines.extend(warnings)
    return summary, "\n".join(lines)
