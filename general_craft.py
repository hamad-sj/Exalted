"""One local improvement at a time, using only the actual item and its class pool."""
import re

import craft_catalog as db
import crafting
import craft_rules
import general_score
import market


# Descriptions are matched against full effect signatures, so a hybrid local
# defence prefix doesn't also block the separate flat and percent families.
GOALS = {
    "#tomaximumlife": "maximum Life",
    "#%increasedmovementspeed": "Movement Speed",
    "#%tochaosresistance": "Chaos Resistance",
    "#%tofireresistance": "Fire Resistance",
    "#%tocoldresistance": "Cold Resistance",
    "#%tolightningresistance": "Lightning Resistance",
    "#%toallelementalresistances": "all Elemental Resistances",
    "#%ofarmouralsoappliestoelementaldamage": "Armour applied to Elemental Damage",
    "#toarmour": "flat Armour",
    "#%increasedarmour": "increased Armour",
    "#toevasionrating": "flat Evasion",
    "#%increasedevasionrating": "increased Evasion",
    "#tomaximumenergyshield": "maximum Energy Shield",
    "#%increasedenergyshield": "increased Energy Shield",
    "#tospirit": "Spirit",
    "#tomaximummana": "maximum Mana",
    "#%increasedcastspeed": "Cast Speed",
    "#%increasedspelldamage": "Spell Damage",
    "#%increasedattackspeed": "Attack Speed",
    "#%increasedphysicaldamage": "increased Physical Damage",
    "adds#to#physicaldamage": "added Physical Damage",
    "adds#to#physicaldamagetoattacks": "Physical Damage to Attacks",
    "#%increasedelementaldamagewithattacks": "Elemental Damage with Attacks",
    "#%increasedcriticalhitchance": "Critical Hit Chance",
    "#%tocriticaldamagebonus": "Critical Damage Bonus",
    "#tolevelofallmeleeskills": "Melee Skill levels",
    "#tolevelofallspellskills": "Spell Skill levels",
}


def _priority(tier, tags):
    key = tier.keys[0]
    if key == "#%increasedmovementspeed":
        return 110
    if "energyshield" in key and tags & {"mana", "energyshield", "energyshield_scale"}:
        return 108
    if key == "#tomaximumlife":
        return 105
    if (("physicaldamage" in key and tags & {"physical", "phys_scale", "speed"}) or
            ("elementaldamagewithattacks" in key and "element" in tags) or
            ("attackspeed" in key and tags & {"physical", "element", "phys_scale"}) or
            ("castspeed" in key and "spell" in tags) or ("spelldamage" in key and "cast" in tags)):
        return 102
    if "armouralsoapplies" in key and tags & {"armour", "armour_scale"}:
        return 98
    if "resistance" in key:
        return 95 if "chaos" in key or "allelemental" in key else 90
    if "armour" in key and tags & {"armour", "armour_scale", "conversion"}:
        return 94
    if "skill" in key or "speed" in key:
        return 86
    return 80


def _targets(pool, level, affixes, rows):
    occupied = set()
    for a in affixes:
        keys = tuple(map(db.signature, a.lines))
        occupied.update(t.family for t in pool if t.side == a.side and t.keys == keys)
    tags = set().union(*(r.tags for r in rows))
    choices = [t for t in pool if t.level <= level and t.family not in occupied
               and len(t.keys) == 1 and t.keys[0] in GOALS and t.limits[0]
               and (t.source == "normal" or t.source.startswith("Greater Essence of "))]
    return sorted(choices, key=lambda t: (_priority(t, tags), t.level), reverse=True)


def _describe(t):
    def span(pair):
        lo, hi = pair
        return f"{lo:g}–{hi:g}" if lo != hi else f"{lo:g}"

    amount = " to ".join(map(span, t.limits[0]))
    return amount + ("%" if "%" in t.keys[0] else "") + " " + GOALS[t.keys[0]]


def _mark(slug):
    if slug in {"Amulets", "Rings"}:
        return "Vermilion Gold"
    if slug.startswith(tuple(name + "_" for name in db.ARMOUR.values())) or slug in {
            "Belts", "Tower_Shields", "Crest_Shields", "Targes", "Bucklers", "Foci"}:
        return "Scarlet Hide"
    return "Crimson Iron"


def _repair(route, affixes, rows, ordinary, league, slug, item, pool):
    # A high numeric tier alone doesn't make a niche mod a keeper, but
    # never nominate a locked, ungraded or high-utility roll for replacement.
    weak = sorted((row.strength, i) for i, row in enumerate(rows)
                  if row.strength is not None and row.strength < 50 and not row.fractured
                  and row.tier != 1 and not (row.tags & {"life", "move", "skills", "conversion"}))
    if not weak:
        return route.stop("Keep this item. No clear low-value roll to replace.")
    for _, i in weak:
        victim = affixes[i]
        goal = next((t for t in ordinary if t.side == victim.side), None)
        if goal:
            break
    else:
        return route.stop("Keep the current rolls. No verified improvement fits the weak slot.")
    name = rows[i].text
    target = GOALS[goal.keys[0]]
    side = crafting.SIDE[victim.side]
    route.mods[i] = ("Replace", name)
    route.reason = f"Full item · Replace {name} for a chance at {target}."
    if slug.startswith("Body_Armours_"):
        route.repairs = craft_rules.repairs(item, affixes, victim, pool, league, _describe(goal))
        if route.repairs:
            route.note = crafting.repair_note(affixes)
            return route.stop(f"{name}  →  {_describe(goal)}")
    removable = [a for a in affixes if a.side == victim.side and not a.fractured]
    if victim.desecrated and sum(a.desecrated for a in affixes) == 1:
        protect = "Omen of Light"
    elif len(removable) == 1:
        protect = crafting.omen(victim.side, "Annulment")
    elif ("conquerors of wraeclast" in league.casefold() and not victim.desecrated
          and not any(a.fractured for a in affixes)):
        mark = craft_rules.mark_for(_mark(slug), item.item_level)
        route.add("Mark only the weak " + side,
                  f"Only on an unreforged item without fractures. Use {mark} and select {name} only. "
                  "Skip if you need this stat or cannot accept a permanent miss.", mark, risky=True)
        route.add("Reforge once",
                  f"At the Forgemaster’s Bench, reforge the marked item. Aim for {target}. "
                  "The replacement is random and permanently fractured. Stop and rescan.", risky=True)
        return route
    else:
        route.mods[i] = ("Weak", name)
        return route.stop(f"Keep as-is. Removing {name} could cost another {side}. Avoid a random annul.")
    route.add("Free the " + side, f"Confirm {name} is the only eligible roll. Activate the Omen, "
              "then apply the Orb of Annulment. Rescan before refilling.", protect, "Orb of Annulment", risky=True)
    route.add("Refill only if the intended slot opened",
              f"With five rolls left, use one Exalted Orb. Aim for {target}. The result is random.", "Exalted Orb")
    return route


def plan(item, pool=None, league=market.DEFAULT_LEAGUE):
    result = crafting.Plan()
    if re.search(r"(?im)^sanctified\s*$", item.raw):
        return result.stop("Sanctified item. Skip ordinary crafting.")
    if item.corrupted or item.mirrored or item.unidentified or item.rarity not in ("Normal", "Magic", "Rare"):
        return result.stop("No ordinary crafting here. Check rarity, identification and item restrictions.")
    slug = general_score.pool_slug(item)
    pool = db.bundled(slug) if pool is None else pool
    if not pool or not item.item_level:
        return result.stop("Check the item level and base. No verified modifier table available.")
    affixes = crafting.affixes_for(item, pool)
    rows = [general_score.grade_roll(a, pool) for a in affixes]
    result.mods = [("Locked" if r.fractured else "Keep", r.text) for r in rows]
    count = result.count = len(affixes)
    counts = {s: sum(a.side == s for a in affixes) for s in ("P", "S")}
    result.prefixes, result.suffixes = counts["P"], counts["S"]
    if re.search(r"forgemark|bloodmark|unrevealed|unidentified modifier|essence of the breach", item.raw, re.I):
        return result.stop("Resolve special marks or reveals and verify eligibility before spending.")
    if "fractured item" in item.raw.lower() and not any(a.fractured for a in affixes):
        return result.stop("The fractured roll is unknown. Check the locked modifier first.")
    limit = {"Normal": 0, "Magic": 1, "Rare": 3}[item.rarity]
    if count != sum(counts.values()) or max(counts.values()) > limit:
        return result.stop("Check the advanced item description. The open slots are uncertain.")
    choices = _targets(pool, item.item_level, affixes, rows)
    ordinary = [t for t in choices if t.source == "normal"]
    if count == 6:
        return _repair(result, affixes, rows, ordinary, league, slug, item, pool)
    if item.rarity == "Magic" and count == 2:
        essence = next((t for t in choices if t.source != "normal"), None)
        if essence:
            result.reason = f"Keep both rolls. Add {GOALS[essence.keys[0]]} as a {crafting.SIDE[essence.side]}."
            result.add("Upgrade to rare", f"Right-click the essence, then left-click the magic item. "
                       f"It adds {_describe(essence)} and keeps both existing rolls.", essence.source)
            higher = next((t for t in ordinary if t.keys == essence.keys and t.level > essence.level), None)
            if higher:
                result.options.append(crafting.Step("Alternative · higher ceiling",
                    f"Use a Regal Orb instead. {_describe(higher)} is possible at this level, "
                    "but any eligible mod can roll. Rescan after the upgrade.", ("Regal Orb",)))
            return result
        if ordinary:
            result.reason = "Keep both rolls. Aim for " + GOALS[ordinary[0].keys[0]] + "."
            result.add("Upgrade to rare", "Use one Regal Orb on the magic item. It adds one random roll.", "Regal Orb")
            return result
    available = [t for t in ordinary if counts[t.side] < (3 if item.rarity == "Rare" else 1)]
    if not available:
        return result.stop("Keep this item. No verified new target fits the available slots.")
    best = available[0]
    side = crafting.SIDE[best.side]
    if item.rarity == "Normal":
        result.reason = "Start with a useful roll. Aim for " + _describe(best) + "."
        result.add("Make magic", "Apply one Orb of Transmutation. The first roll is random.", "Orb of Transmutation")
    elif item.rarity == "Magic":
        result.reason = f"Test the open {side}. Aim for {_describe(best)}."
        result.add("Add one magic roll", "Apply one Orb of Augmentation. Check the result before upgrading.",
                   "Orb of Augmentation")
    else:
        forced = max(counts.values()) == 3
        result.reason = (f"Only {side} slots remain. " if forced else f"Prefer a {side}. ") + "Aim for " + _describe(best) + "."
        detail = "Existing rolls stay. " + ("The side is fixed, the result is random." if forced else
                                            "The new roll can land on either side.")
        result.add("Add one roll", "Apply one Exalted Orb. " + detail, "Exalted Orb")
        if not forced:
            result.options.append(crafting.Step("Force a " + side,
                f"Activate the Omen before the Exalted Orb. This fixes the {side} side only.",
                (crafting.omen(best.side, "Exaltation"), "Exalted Orb")))
    return result
