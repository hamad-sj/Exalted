"""Shared level, eligibility and risk checks for both Improve modes."""
from dataclasses import dataclass, replace
import re

import craft_catalog as db

def mark_for(base_mark, level):
    if not level:
        return None
    if level <= 64:
        return base_mark
    return {"Scarlet Hide":"Incurable Hide", "Crimson Iron":"Sanguine Iron",
            "Vermilion Gold":"Auric Gold"}[base_mark]


def leveling_target(target, goals, pool, level):
    """Keep the selected variant intact. Only lower identified normal single-effect tiers."""
    if not level:
        return None
    revised = list(target.mods)
    for g in goals:
        t = g.tier
        if not t or t.level <= level:
            continue
        if t.source != "normal" or len(t.keys) != 1 or len(g.lines) != 1:
            return None
        line = g.lines[0]
        if not db.bounds(line) or "(" in line or "-" in line or "reduced" in line.lower():
            return None
        compatible = (r for r in pool if r.source=="normal" and r.side==t.side
                      and r.family==t.family and r.keys==t.keys and r.level<=level)
        best = max(compatible, key=lambda r:r.level, default=None)
        if not best or len(best.limits[0]) != len(db.bounds(line)):
            return None
        limits = iter(best.limits[0])
        lowered = db.NUMBER.sub(lambda m: f"{next(limits)[0]:g}", line)
        if not best.fits(lowered, True):
            return None
        revised[revised.index(line)] = lowered
    return replace(target, mods=tuple(revised)) if tuple(revised)!=target.mods else None


@dataclass(frozen=True)
class Method:
    title: str
    materials: tuple
    risk: str
    steps: tuple
    removal: str = "random"


def lowest_level(item, affixes, victim, pool):
    """Only offer Whittling as a conditional check when all six levels resolve."""
    if len(item.affix_info)!=len(item.explicit_mods) or not all(m.group for m in item.affix_info):
        return None
    levels = []
    for a in affixes:
        if a.desecrated or a.fractured:
            return None
        possible = {t.level for t in pool if t.side==a.side and t.keys==tuple(map(db.signature,a.lines))
                    and all(t.fits(line,True) for line in a.lines)}
        if len(possible)!=1 or max(possible)>item.item_level:
            return None
        levels.append(possible.pop())
    low = min(levels)
    if levels.count(low)==1 and levels[affixes.index(victim)]==low:
        return low
    return None


def repairs(item, affixes, victim, pool, league, target):
    """Compare alternatives for a full ordinary chest. Never preselect a destructive roll."""
    if (item.rarity!="Rare" or not item.item_level or item.corrupted or item.unidentified or item.mirrored
            or any(a.fractured for a in affixes) or victim.desecrated
            or len(affixes)!=6 or any(sum(a.side==k for a in affixes)!=3 for k in ("P","S"))
            or re.search(r"(?i)\b(forgemark\w*|bloodmark\w*|unrevealed|sanctified|fractured|mirrored)\b",item.raw)):
        return ()
    word, direction = ("prefix","Sinistral") if victim.side=="P" else ("suffix","Dextral")
    name = " / ".join(victim.lines)
    others = [" / ".join(a.lines) for a in affixes if a.side==victim.side and a is not victim]
    danger = f"Random {word}. You could lose " + " or ".join(others) + "."
    methods = []
    desecrated = any(a.desecrated for a in affixes) or "desecrated" in item.raw.lower()
    low = lowest_level(item, affixes, victim, pool) if not desecrated and "(crafted)" not in item.raw.lower() else None
    if low is not None:
        methods.append(Method("Check lowest mod", ("Omen of Whittling","Chaos Orb"),
            f"Estimated mod level {low}. Only proceed if {name} is the sole lowest-level modifier. Stop if uncertain.",
            ("Verify every mod level. Tier numbers alone cannot tell you which mod goes.",
             "Disable other omens. Activate Whittling, then right-click the Chaos Orb and left-click the armour once.",
             f"Look for {target}. The replacement is random."), removal="lowest"))
    if not desecrated:
        for bone in (("Gnawed Rib","Preserved Rib") if item.item_level<=64 else ("Preserved Rib",)):
            methods.append(Method("Well of Souls  ·  random "+word, (f"Omen of {direction} Necromancy",bone),danger,
                (f"Check for an existing desecrated mod. Stop if present. Disable other omens and activate {direction} Necromancy.",
                 f"Right-click {bone}, then left-click the armour once. The omen fixes the {word} side only.",
                 f"At the Well of Souls, reveal the choices. Look for {target}. Compare the offers before choosing.")))
    methods.append(Method("Random "+word,(f"Omen of {direction} Erasure","Chaos Orb"),danger,
        (f"Disable other omens and activate {direction} Erasure.",
         f"Right-click one Chaos Orb, then left-click the armour. This removes one random {word}.",
         f"Check for {target}. Stop on a miss.")))
    if "conquerors of wraeclast" in league.casefold() and "reforged" not in item.raw.lower():
        mark = mark_for("Scarlet Hide",item.item_level)
        methods.append(Method("Choose the mod  ·  permanent",(mark,),
            "You choose the lost roll. The replacement is random and permanently fractured.",
            (f"Confirm this is an unreforged item. Use {mark} to mark only {name}.",
             f"Check the mark at the Reforging Bench. Reforge once and check for {target}."), removal="mark"))
    return tuple(methods)


def ordered(methods, quotes):
    def key(method):
        value = quotes.total(method.materials)
        return value is None, value or 0
    return sorted(methods,key=key)
