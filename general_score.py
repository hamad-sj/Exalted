"""Local crafting potential. No guide, prices or trade data enter this score."""
from dataclasses import dataclass
import re

import craft_catalog as catalog
import crafting
import gear_guide


@dataclass(frozen=True)
class Roll:
    text: str
    tier: int | None
    inferred: bool
    strength: int | None
    tags: frozenset
    side: str
    fractured: bool


@dataclass(frozen=True)
class Assessment:
    score: int | None
    rows: tuple
    synergies: tuple
    open_slots: int
    stage: str
    note: str

    @property
    def label(self):
        return f"General {self.score}/100" if self.score is not None else "General —"

    @property
    def summary(self):
        return "   ·   ".join((self.stage, *self.synergies[:2]))

    @property
    def partial(self):
        return self.score is not None and any(row.strength is None for row in self.rows)

    @property
    def protect(self):
        return tuple(row.text for row in self.rows
                     if row.tier == 1 and row.strength >= 80 and not row.fractured)


# First match per line. A hybrid gets the strongest applicable weight once.
# These are utility judgements, independent of current league demand.
RULES = [
    (r"^#tomaximumlife$", 100, "life"),
    (r"^#%increasedmovementspeed$", 100, "move"),
    (r"^#tolevelof.*skills?", 100, "skills"),
    (r"^#%to(?:all)?(?:elemental|chaos|cold|fire|lightning)resistances?$", 92, "res"),
    (r"^#%ofarmouralsoappliesto", 96, "conversion"),
    (r"^#tospirit$", 97, "spirit"),
    (r"^#tomaximummana$", 80, "mana"),
    (r"^#to(?:allattributes|strength|intelligence|dexterity)$", 82, "attribute"),
    (r"^#%increasedattackspeed$", 98, "speed"),
    (r"^#%increasedcastspeed$", 93, "cast"),
    (r"^#%increasedspelldamage$", 97, "spell"),
    (r"^adds#to#physicaldamage", 96, "physical"),
    (r"^#%increasedphysicaldamage$", 97, "phys_scale"),
    (r"^adds#to#(?:cold|fire|lightning)damage", 91, "element"),
    (r"^#%increasedelementaldamagewithattacks", 96, "element_scale"),
    (r"^#%.*critical(?:hit|strike)chance", 91, "crit"),
    (r"^#%.*criticaldamagebonus", 91, "crit_damage"),
    (r"^#%increasedrarityofitems", 81, "rarity"),
    (r"^#%.*chancetoblock|^#%increasedblockchance", 88, "block"),
    (r"^#%increasedlightradius|^#%reduced.*durationonyou", 35, "situational"),
    (r"^#toaccuracyrating|^#tostunthreshold|perenemykilled", 55, "situational"),
]
for defence in ("armour", "evasion", "energyshield"):
    RULES.extend([(f"^#to(?:maximum)?{defence}", 91, defence),
                  (f"^#%increased{defence}", 91, defence + "_scale")])
RULES = [(re.compile(pattern), weight, tag) for pattern, weight, tag in RULES]

PAIRS = (
    ("Armour stacking", {"armour"}, {"armour_scale", "conversion"}),
    ("Evasion stacking", {"evasion"}, {"evasion_scale"}),
    ("Energy Shield stacking", {"energyshield"}, {"energyshield_scale"}),
    ("Physical attacks", {"physical"}, {"phys_scale", "speed"}),
    ("Elemental attacks", {"element"}, {"element_scale", "speed"}),
    ("Spell casting", {"cast"}, {"spell", "mana"}),
    ("Critical hits", {"crit"}, {"crit_damage"}),
    ("Life + resistance", {"life"}, {"res"}),
    ("Life + armour", {"life"}, {"armour", "armour_scale"}),
    ("Mana + Energy Shield", {"mana"}, {"energyshield", "energyshield_scale"}),
    ("Movement + defence", {"move"}, {"life", "res", "energyshield"}),
)


def pool_slug(item):
    kind = gear_guide._class(item.item_class)
    kind = {"bodyarmor": "bodyarmour", "scepter": "sceptre"}.get(kind, kind)
    return catalog.class_pool(kind, item.gear_properties)


def _tier(affix, pool):
    """Respect the game's tier. Infer only an unambiguous complete natural roll."""
    keys = tuple(catalog.signature(line) for line in affix.lines)
    family = [t for t in pool if t.source == "normal" and t.keys == keys
              and (not affix.side or t.side == affix.side)]
    matches = [t for t in family if all(t.fits(line, True) for line in affix.lines)]
    if len(matches) != 1:
        return affix.tier, .5
    match = matches[0]
    rank = 1 + len({t.level for t in family if t.family == match.family and t.level > match.level})
    if affix.tier and rank != affix.tier:
        return affix.tier, .5
    positions = [(val - lo) / (hi - lo) for line, limits in zip(affix.lines, match.limits)
                 for (val, _), (lo, hi) in zip(catalog.bounds(line), limits) if hi > lo]
    return rank, sum(positions) / len(positions) if positions else 1


def grade_roll(affix, pool):
    tier, position = _tier(affix, pool)
    tags, utility = set(), 0
    for line in affix.lines:
        key = catalog.signature(line)
        for pattern, weight, tag in RULES:
            if pattern.search(key):
                tags.add(tag)
                utility = max(utility, weight)
                break
    strength = None
    if tier:
        # Tier dominates roll position. Unknown effects get modest credit only.
        strength = round((utility or 50) * max(.15, .84 ** (tier - 1)) * (.90 + .10 * position))
    return Roll(" / ".join(affix.lines), tier, bool(tier and not affix.tier), strength,
                frozenset(tags), affix.side, affix.fractured)


def _synergies(rows):
    useful = [r.tags for r in rows if (r.strength or 0) >= 45]
    return tuple(name for name, first, second in PAIRS
                 if any(i != j and a & first and b & second
                        for i, a in enumerate(useful) for j, b in enumerate(useful)))


def assess(item):
    if item.unidentified or item.rarity not in ("Normal", "Magic", "Rare"):
        return None
    kind = gear_guide._class(item.item_class)
    if kind not in (set(catalog.ARMOUR) | set(catalog.OTHER) | {"bodyarmor", "shield", "scepter"}):
        return None
    pool = catalog.bundled(pool_slug(item))
    rows = tuple(grade_roll(a, pool) for a in crafting.affixes_for(item, pool))
    locked = item.corrupted or item.mirrored
    count = len(rows)
    open_slots = 0 if locked else max(0, 6 - count)
    level = item.item_level
    access = min(1, (level or 0) / 82)
    if not count and item.rarity == "Normal":
        value = round(50 * access) if level and not locked else None
        return Assessment(value, rows, (), open_slots, "Unrolled base",
                          "Item level only. Check the base and implicit before spending.")
    known = [r.strength for r in rows if r.strength is not None]
    if not known or count > 6:
        return Assessment(None, rows, (), 0, "Insufficient roll data",
                          "No reliable tier assessment. Check the advanced modifier text.")
    links = _synergies(rows)
    quality = .65 * sum(known) / len(known) + .35 * max(known)
    coverage = len(known) / count
    # Grade what has rolled, not six hypothetical slots. Potential is earned
    # by a useful anchor on a craftable base. Locked gear needs actual depth.
    depth = sum(v >= 60 for v in known)
    potential = 10 * access * (open_slots / 5) * (max(known) / 100)
    value = (.76 * quality + min(12, 3 * depth) + min(12, 7 * len(links)) + potential)
    if locked:
        value *= min(1, count / 5)
    score = min(100, round(value * (.55 + .45 * coverage)))
    if locked:
        stage = "Locked · existing rolls only"
    elif not open_slots:
        stage = "Full item"
    elif score >= 80:
        stage = "Strong crafting base"
    elif score >= 60:
        stage = "Promising base"
    else:
        stage = "Limited potential"
    note = f"{len(known)}/{count} affixes graded"
    if not locked:
        note += f" · {open_slots} open at rare"
    if coverage < 1:
        note += " · partial estimate"
    return Assessment(score, rows, links, open_slots, stage, note)
