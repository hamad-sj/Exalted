"""Plan one conditional crafting pass. Never send input to the game."""
from dataclasses import dataclass, field, replace
import re

import craft_catalog as db
import craft_rules
import market
import gear_guide
import gear_score
from item_parser import AffixInfo, ParsedItem

SIDE = {"P": "prefix", "S": "suffix", "": "affix"}
MAGIC_ONLY = {"lifeflask", "manaflask", "utilityflask", "charm"}
ARMOUR = set(db.ARMOUR) | {"towershield", "crestshield", "targe", "buckler", "focus"}
SPECIAL = {"Essence of " + name for name in
           ("Hysteria", "Horror", "Insanity", "Delirium", "the Abyss", "the Breach")}


def replacement(source):
    return source in SPECIAL or source.startswith("Perfect Essence of ") or source.endswith(" Alloy")


@dataclass(frozen=True)
class Step:
    title: str
    detail: str
    materials: tuple = ()
    risky: bool = False


@dataclass
class Plan:
    count: int = 0
    prefixes: int = 0
    suffixes: int = 0
    level: int = 0
    reason: str = ""
    steps: list = field(default_factory=list)
    mods: list = field(default_factory=list)
    options: list = field(default_factory=list)
    alternative: object = None
    leveling: object = None
    repairs: tuple = ()
    note: str = ""

    def stop(self, reason):
        self.reason = reason
        return self

    def add(self, title, detail, *materials, risky=False):
        self.steps.append(Step(title, detail, materials, risky))


@dataclass(frozen=True)
class Goal:
    lines: tuple
    tier: db.Tier | None
    essence: db.Tier | None
    origin: str

    @property
    def name(self):
        return " / ".join(self.lines)

    @property
    def side(self):
        return self.tier.side if self.tier else ""


@dataclass
class Affix:
    lines: list
    side: str
    fractured: bool
    desecrated: bool
    goals: list = field(default_factory=list)
    keep: bool = False
    tier: int | None = None


def slug_for(item, target):
    if target.unique:
        return ""
    # Older guide files have no defence fields. Detect hybrid bases from flat rolls.
    stats = target.defences
    if not stats:
        flat = [s for s in db.DEFENCES if any(re.fullmatch(r"\+?\d+ to " + s, m, re.I)
                                              for m in target.mods)]
        stats = flat if len(flat) > 1 else item.gear_properties or flat
    return db.pool_name(target, stats)


def _ring_alternative(target, pool):
    """Offer a separate, explicit compromise for planner-only ring rolls."""
    if db.kind(target) != "ring":
        return None
    revised = []
    for line in target.mods:
        if any(t.fits(line) for t in pool):
            revised.append(line)
            continue
        if re.fullmatch(r"\+\d+ to maximum Life", line, re.I):
            template = line
        elif re.fullmatch(r"Adds \d+ to \d+ (?:Fire|Cold|Lightning|Physical) Damage(?: to Attacks)?", line, re.I):
            template = line if line.lower().endswith(" to attacks") else line + " to Attacks"
        else:
            return None
        tiers = [t for t in pool if t.source == "normal" and t.keys == (db.signature(template),)]
        if not tiers:
            return None
        top = max(tiers, key=lambda t: t.level)
        limits = iter(top.limits[0])
        revised.append(db.NUMBER.sub(lambda m: f"{min(float(m[0]), next(limits)[1]):g}", template))
    return replace(target, mods=tuple(revised)) if tuple(revised) != target.mods else None


def goals_for(target, pool):
    remaining = list(enumerate(target.mods))
    while remaining:
        i, line = remaining.pop(0)
        lines = [line]
        origin = target.origins[i] if i < len(target.origins) else ""
        choices = [t for t in pool if t.fits(line)]
        # Require the complete effect of a hybrid if the guide lists both lines.
        for key in dict.fromkeys(k for t in choices for k in t.keys if k != db.signature(line)):
            extra = next((pair for pair in remaining if db.signature(pair[1]) == key), None)
            if extra and any(t.fits(extra[1]) for t in choices):
                lines.append(extra[1])
                remaining.remove(extra)
                choices = [t for t in choices if t.fits(extra[1])]
        regular = [t for t in choices if t.source == "normal"]
        # Only use the three ordinary magic-to-rare Essence grades here.
        essences = [t for t in choices if re.match(r"(?:(?:Lesser|Greater) )?Essence of ", t.source)
                    and not replacement(t.source)]
        special = [t for t in choices if t.source.startswith(("bloodmark", "desecrated"))
                   or replacement(t.source)]
        tier = min(regular or essences or special, key=lambda t: (len(t.keys), t.level), default=None)
        essence = min(essences, key=lambda t: t.level, default=None)
        yield Goal(tuple(lines), tier, essence, origin)


def affixes_for(item, pool):
    grouped = {}
    for i, line in enumerate(item.explicit_mods):
        meta = item.affix_info[i] if i < len(item.affix_info) else AffixInfo()
        key = meta.group or -i-1
        affix = grouped.setdefault(key, Affix([], meta.side, False, False))
        if meta.tier:
            affix.tier = meta.tier
        affix.lines.append(line)
        affix.fractured |= meta.fractured
        affix.desecrated |= meta.desecrated
    result = []
    for group, a in grouped.items():
        matches = [t for t in pool if all(t.fits(l, True) for l in a.lines)]
        if not a.side:
            sides = {t.side for t in matches}
            if len(sides) == 1:
                a.side = sides.pop()
        if group < 0 and result and not any(len(t.keys) == 1 for t in matches):
            last = result[-1]
            if any(tuple(map(db.signature, last.lines + a.lines)) == t.keys and
                   all(t.fits(l, True) for l in last.lines) for t in matches):
                last.lines.extend(a.lines)
                last.fractured |= a.fractured
                last.desecrated |= a.desecrated
                continue
        result.append(a)
    # Plain copies can omit affix boundaries. Only resolve an otherwise
    # impossible slot count when exactly one adjacent hybrid fits both rolls.
    if grouped and all(group < 0 for group in grouped) and item.rarity in ("Magic", "Rare"):
        limit = 1 if item.rarity == "Magic" else 3
        for side in ("P", "S"):
            if sum(a.side == side for a in result) != limit + 1:
                continue
            possible = []
            for i, (a, b) in enumerate(zip(result, result[1:])):
                if a.side != side or b.side != side or len(a.lines) + len(b.lines) != 2:
                    continue
                lines = a.lines + b.lines
                keys = tuple(map(db.signature, lines))
                if any(t.side == side and t.source == "normal" and t.keys == keys
                       and t.level <= (item.item_level or 0) and all(t.fits(l, True) for l in lines)
                       for t in pool):
                    possible.append(i)
            if len(possible) == 1:
                i = possible[0]
                a, b = result[i:i+2]
                result[i:i+2] = [Affix(a.lines + b.lines, side, a.fractured or b.fractured,
                                       a.desecrated or b.desecrated)]
    return result


def _assess(plan, goals, affixes, pool):
    """Attach whole goals to whole affixes. Never sacrifice half a hybrid."""
    missing, reroll = [], []
    for g in goals:
        want = dict((gear_score._mod(l)[0], gear_score._mod(l)[3]) for l in g.lines)
        matches = []
        for a in affixes:
            have = {gear_score._mod(l)[0]: gear_score._mod(l)[3] for l in a.lines}
            if want.keys() <= have.keys():
                matches.append((all(have[k] >= v for k, v in want.items()), a))
        info = (f" · {SIDE[g.side]} · iLvl {g.tier.level}+" if g.tier else "")
        if g.tier and g.tier.source != "normal":
            info += " · " + g.tier.source
        if g.origin:
            info += " · guide " + g.origin
        if not matches:
            missing.append(g)
            plan.mods.append(("Aim", g.name + info))
            continue
        good, a = max(matches, key=lambda pair: pair[0])
        a.goals.append(g)
        divine = not good and not a.fractured and not a.desecrated and any(
            all(t.fits(l, True) for l in a.lines) and all(t.fits(l) for l in g.lines)
            and t.source == "normal" for t in pool)
        a.keep |= good or divine
        if divine:
            reroll.append(g)
        elif not good:
            missing.append(g)
        status = "Keep" if good else "Reroll" if divine else "Upgrade"
        text = " / ".join(a.lines) + (" · fractured" if a.fractured else "")
        plan.mods.append((status, text + ("" if good else " → " + g.name) + info))
    for a in affixes:
        if not a.goals:
            plan.mods.append(("Locked" if a.fractured else "Extra", " / ".join(a.lines)))
    return missing, reroll


def omen(side, effect):
    return "Omen of " + ("Sinistral" if side == "P" else "Dextral") + " " + effect


def _clear(plan, side, affixes, kind, blocked, level, league):
    """Select the least destructive way to free a needed side, then require a rescan."""
    candidates = [a for a in affixes if a.side == side and not a.fractured]
    bad = [a for a in candidates if not a.keep and (blocked is None or blocked is a)]
    if not bad:
        return plan.stop("No replaceable " + SIDE[side] + ". Keep this piece and start on a fresh base.")
    chosen = next((a for a in bad if a.desecrated), bad[0])
    label = " / ".join(chosen.lines)
    if chosen.desecrated:
        plan.add("Remove the desecrated " + SIDE[side], "Remove " + label + " only. Verify the desecrated tag first.",
                 "Omen of Light", "Orb of Annulment", risky=True)
    elif all(not a.keep for a in candidates) and (blocked is None or len(candidates) == 1):
        plan.add("Free a " + SIDE[side], f"Removes one random {SIDE[side]} from {len(candidates)} eligible. "
                 "All are below target or extra. Check that you can lose any of them.",
                 omen(side, "Annulment"), "Orb of Annulment", risky=True)
        plan.options.append(Step("Alternative · swap in one action",
            "Remove a random " + SIDE[side] + " and add a random roll. The Omen only controls removal. "
            "Use instead of the removal and refill steps, then rescan.", (omen(side, "Erasure"), "Chaos Orb"), True))
    else:
        plan.stop("Stop before removal. A random " + SIDE[side] + " could miss or destroy a wanted roll.")
        if level and "conquerors of wraeclast" in league.casefold() and not any(a.fractured for a in affixes):
            mark = ("Scarlet Hide" if kind in ARMOUR or kind == "belt" else
                    "Vermilion Gold" if kind in {"ring", "amulet"} else "Crimson Iron")
            mark = craft_rules.mark_for(mark, level)
            plan.options.append(Step("One-time reforge · Conquerors only",
                "On an unreforged rare, mark only " + label + " then reforge at the Forgemaster’s Bench. "
                "The replacement is random and permanently fractured. A miss may ruin the base.", (mark,), True))
        plan.options.append(Step("Risky removal · avoid on valuable gear",
            f"One random {SIDE[side]} is lost. {sum(a.keep for a in candidates)} of {len(candidates)} "
            "eligible rolls are protected in this plan. No exact selection.",
            (omen(side, "Annulment"), "Orb of Annulment"), True))
        return plan
    return None


def _reveal(plan, goal, kind, constrain):
    bone = ("Preserved Rib" if kind in ARMOUR else "Preserved Collarbone"
            if kind in {"ring", "amulet", "belt"} else "Preserved Jawbone")
    materials = [omen(goal.side, "Necromancy")] if constrain else []
    if goal.tier.source.endswith("Ulaman") and kind not in ARMOUR:
        materials.append("Omen of the Sovereign")
    plan.add("Desecrate an open " + SIDE[goal.side], "Leave one slot free. Use the bone on the rare. "
             "At the Well of Souls, reveal and choose " + goal.name + " if offered. Stop on a miss.",
             *materials, bone)
    plan.options.append(Step("Optional second reveal", "Activate in inventory before revealing at the Well of Souls "
                              "for one reroll of the choices.", ("Omen of Abyssal Echoes",)))


def _magic_checkpoint(plan, affixes, pending, counts):
    """Try an open magic slot before considering costly, irreversible cleanup."""
    bad = [a for a in affixes if not a.keep]
    if not bad:
        return None
    blocked = [a for a in bad if a.goals or counts[a.side] + sum(g.side == a.side for g in pending) > 3]
    if not blocked:
        return None  # Extras fit alongside the requested rolls.
    a = blocked[0]
    label = " / ".join(a.lines)
    reason = f"{label} occupies a needed {SIDE[a.side]}."
    if a.fractured:
        return plan.stop(reason + " It is fractured. Choose a fresh base.")
    if len(bad) > 1:
        return plan.stop("Neither magic roll meets the guide. Compare a fresh base before spending.")
    opposite = [g for g in pending if g.side != a.side and g.tier.source == "normal"]
    if plan.count == 1 and opposite:
        goal = max(opposite, key=lambda g: g.tier.level)
        plan.add("Test the open " + SIDE[goal.side],
                 "Aim for " + goal.name + " or another target " + SIDE[goal.side] +
                 ". Rescan before upgrading. On a miss, compare a fresh base.", "Orb of Augmentation")
        reason += " Test one roll before investing."
    else:
        reason += " Compare removal with a fresh base before upgrading."
    protect = [b for b in affixes if b is not a and not b.fractured]
    materials = (omen(a.side, "Annulment"),) if protect else ()
    if protect:
        detail = "Activate the Omen to protect the opposite roll, then annul "
    elif plan.steps:
        detail = "Before adding any other roll, an Annulment can only remove "
    else:
        detail = "The only removable roll is "
    plan.options.append(Step("Remove the " + SIDE[a.side],
                             detail + label + ". Check the cost against another base. Rescan after removal.",
                             (*materials, "Orb of Annulment"), True))
    return plan.stop(reason)


def _magic(plan, item, pending, counts, level):
    """Reserve one reachable family for an essence. Magic can hold one of each side."""
    candidates = [g for g in pending if g.essence and g.essence.level <= level]
    def priority(g):
        # Keep one roll on each side available for transmutation and augmentation.
        sides = {x.side for x in pending if x != g and not counts[x.side] and x.tier.source == "normal"}
        return g.tier.source != "normal", len(sides), g.essence.level

    ess = max(candidates, key=priority, default=None)
    if ess:
        pending.remove(ess)
    for i in range(plan.count, 2):
        choices = [g for g in pending if not counts[g.side] and g.tier.source == "normal"]
        if not choices:
            break
        goal = max(choices, key=lambda g: (g.origin != "desecrated", g.tier.level))
        pending.remove(goal)
        counts[goal.side] += 1
        plan.add("Make magic" if i == 0 and item.rarity == "Normal" else "Add a magic roll",
                 "Aim for " + goal.name + ". Random roll. Rescan before upgrading.",
                 "Orb of Transmutation" if i == 0 and item.rarity == "Normal" else "Orb of Augmentation")
    if ess:
        if not sum(counts.values()) and item.rarity == "Normal":
            plan.add("Make magic", "Roll a useful first mod outside the reserved family. Rescan before upgrading.",
                     "Orb of Transmutation")
            return False
        limits = ess.essence.limits[0]
        span = " / ".join(f"{lo:g}–{hi:g}" for lo, hi in limits)
        plan.add("Upgrade to rare", f"Target {ess.name} (roll {span}). Skip if this mod already exists.",
                 ess.essence.source)
        counts[ess.side] += 1
    else:
        ordinary = [g for g in pending if g.tier.source == "normal"]
        if not ordinary:
            if pending:
                plan.add("Upgrade to rare", "Only with useful magic rolls. Add one random modifier, then rescan.",
                         "Regal Orb")
            return not pending
        goal = max(ordinary, key=lambda g: (g.origin != "desecrated", g.tier.level))
        pending.remove(goal)
        plan.add("Upgrade to rare", "Keep current rolls and add one random mod. Continue only if you hit " +
                 goal.name + ".", "Regal Orb")
        counts[goal.side] += 1
    return True


def _order_exalts(pending, counts, prices):
    """Complete one side so later Exalts need no Omen. Only reorder plain additions."""
    if any(g.tier.source != "normal" or g.origin == "desecrated" for g in pending):
        return
    slots = {side: 3 - counts[side] for side in counts}
    needed = {side: sum(g.side == side for g in pending) for side in counts}
    if any(needed[s] > slots[s] or not needed[s] for s in counts):
        return
    fillable = [s for s in counts if needed[s] == slots[s]]
    if not fillable:
        return
    # Prices for both Omens arrive in the same Ritual response. When either is
    # missing, prefer fewer consumables without assuming an unknown cost is zero.
    known = all(omen(s, "Exaltation") in prices for s in counts)

    def cost(s):
        unit = prices[omen(s, "Exaltation")] if known else 1
        return needed[s] * unit, needed[s], s != pending[0].side

    first = min(fillable, key=cost)
    pending.sort(key=lambda g: g.side != first)


def _rare(plan, pending, affixes, counts, kind, prices, item, pool, league):
    used_bone = any(a.desecrated for a in affixes)
    # On a full chest, prefer an independent Life upgrade over sacrificing
    # either part of a hybrid just to chase one of the guide's armour rolls.
    if kind == "bodyarmour" and plan.count == 6:
        life = next((g for g in pending if g.tier.source == "normal"
                     and g.tier.keys == ("#tomaximumlife",)), None)
        thorns = next((a for a in affixes if not a.goals and not a.fractured and a.side=="P"
                       and tuple(map(db.signature,a.lines)) == ("#to#physicalthornsdamage",)), None)
        if life and thorns and not any(life in a.goals or any(
                db.signature(line)=="#tomaximumlife" for line in a.lines) for a in affixes):
            plan.repairs = craft_rules.repairs(item, affixes, thorns, pool, league, life.name)
            if plan.repairs:
                name = thorns.lines[0]
                plan.mods = [("Replace" if text==name else status,text) for status,text in plan.mods]
                plan.note = repair_note(affixes)
                return plan.stop(f"{name}  →  {life.name} or better")
    # Clear a blocking family before spending on other rolls. Never assume a
    # random removal freed that family unless it is the sole eligible mod.
    blocked = {g: a for a in affixes for g in a.goals if g in pending}
    pending.sort(key=lambda g: (g not in blocked, g.tier.source == "bloodmark",
                                g.origin == "desecrated", -g.tier.level))
    if not blocked:
        _order_exalts(pending, counts, prices)
    for g in pending:
        side = g.side
        other = "S" if side == "P" else "P"
        if replacement(g.tier.source):
            candidates = [a for a in affixes if a.side == side and not a.fractured]
            if not candidates and counts[side] < 3:
                plan.add("Prepare a replaceable " + SIDE[side], "Only if you have no keeper on this side. "
                         "Roll once and rescan before replacing it.",
                         *((omen(side, "Exaltation"),) if counts[other] < 3 else ()), "Exalted Orb")
                return plan.stop("Check the next roll before using " + g.tier.source + ".")
            if not candidates or any(a.keep for a in candidates) or (g in blocked and len(candidates) != 1):
                return plan.stop("Cannot safely replace a " + SIDE[side] + " for " + g.name + ". Check a fresh base.")
            plan.add("Replace one " + SIDE[side], "The Omen limits removal to this side. Lose one random "
                     + SIDE[side] + " to add the effect for " + g.name + ". Check the resulting value.",
                     omen(side, "Crystallisation"), g.tier.source, risky=True)
            return plan
        if g.tier.source not in ("normal", "bloodmark") and not g.tier.source.startswith("desecrated"):
            return plan.stop("This effect needs a magic base for " + g.tier.source + ". Start fresh.")
        if g.tier.source == "bloodmark":
            if kind != "boots" or any(a.fractured for a in affixes):
                return plan.stop("This Bloodmark needs a compatible unfractured base. Check trade before spending.")
            junk = next((a for a in affixes if a.side == "S" and not a.keep and not a.goals), None)
            if not junk:
                if counts["S"] >= 3:
                    return plan.stop("No spare suffix to Bloodmark. Do not sacrifice a target suffix.")
                plan.add("Prepare a spare suffix", "Only if no disposable suffix remains. Roll one, then rescan. "
                         "Never mark a keeper.", *((omen("S", "Exaltation"),) if counts["P"] < 3 else ()), "Exalted Orb")
            label = " / ".join(junk.lines) if junk else "the spare suffix"
            plan.add("Bloodmark · Conquerors only", "On unreforged boots mark " + label +
                     ". Reforge at the Forgemaster’s Bench once. Aim for " + g.name +
                     ". The outcome is random and permanent.", "Bloodvial of Eldra", risky=True)
            return plan
        if g in blocked or counts[side] >= 3:
            stopped = _clear(plan, side, affixes, kind, blocked.get(g), item.item_level, league)
            if stopped:
                return stopped
            counts[side] -= 1
            if "Omen of Light" in plan.steps[-1].materials:
                used_bone = False
        constrain = counts[other] < 3
        if g.tier.source.startswith("desecrated") or (g.origin == "desecrated" and not used_bone):
            if used_bone:
                return plan.stop("An existing desecration blocks this reveal. Keep the item and check a fresh base.")
            _reveal(plan, g, kind, constrain)
            used_bone = True
        else:
            materials = (omen(side, "Exaltation"),) if constrain else ()
            why = "Omen fixes the side only." if constrain else f"{SIDE[other].capitalize()}es full. No Omen needed."
            plan.add("Roll a " + SIDE[side], "Aim for " + g.name + ". " + why, *materials, "Exalted Orb")
            if g.tier.level >= 35:
                floor = 50 if g.tier.level >= 50 else 35
                upgrade = "Perfect Exalted Orb" if floor == 50 else "Greater Exalted Orb"
                plan.options.append(Step("Higher floor · step " + str(len(plan.steps)),
                    f"Replace the regular Exalted Orb to exclude modifier levels below {floor}. "
                    "The desired effect is still random. Keep any listed Omen.", (*materials, upgrade)))
        counts[side] += 1
        if len(plan.steps) > 1 and "Orb of Annulment" in plan.steps[-2].materials:
            return plan.stop("Repair one blocked slot, then rescan before planning further.")
    return plan


def repair_note(affixes):
    if any(a.desecrated for a in affixes):
        return "An existing desecrated mod blocks another Rib."
    return ""


def plan(item, target, fresh=False, pool=None, prices=None, league=market.DEFAULT_LEAGUE):
    result = Plan()
    kind = db.kind(target)
    slug = slug_for(item, target)
    pool = db.bundled(slug) if pool is None else pool
    if fresh:
        item = ParsedItem("", item_class=target.kind, rarity="Normal", base_type=target.name)
    goals = list(goals_for(target, pool))
    result.level = max((g.tier.level for g in goals if g.tier), default=0)
    affixes = affixes_for(item, pool)
    counts = {s: sum(a.side == s for a in affixes) for s in ("P", "S")}
    result.count, result.prefixes, result.suffixes = len(affixes), counts["P"], counts["S"]
    missing, reroll = _assess(result, goals, affixes, pool)
    if re.search(r"(?im)^sanctified\s*$",item.raw):
        return result.stop("Sanctified item. Skip ordinary crafting.")
    if item.corrupted or item.mirrored or item.unidentified:
        flag = "Corrupted" if item.corrupted else "Mirrored" if item.mirrored else "Unidentified"
        return result.stop(flag + " item. Skip ordinary crafting. " +
                           ("Identify it first." if item.unidentified else "Keep it or check a replacement on trade."))
    if not goals:
        return result.stop("No explicit target mods were supplied.")
    if gear_guide._class(item.item_class) != gear_guide._class(target.kind):
        return result.stop("Wrong item class. Start with " + target.name + ".")
    if target.unique or item.rarity == "Unique":
        if not target.unique or item.rarity != "Unique" or item.name != target.name:
            return result.stop("Different item. Use trade for " + target.name + ".")
        return result.stop("Keep this unique. Check its roll ranges on trade. A Divine cannot add missing effects.")
    if not missing and not reroll:
        return result.stop("All target rolls met. Keep the item and save your currency.")
    if item.rarity not in ("Normal", "Magic", "Rare"):
        return result.stop("Unsupported rarity. Check the base on trade.")
    if kind in MAGIC_ONLY:
        if item.rarity == "Normal":
            result.add("Make magic", "Aim for one of the listed effects, then check the result.", "Orb of Transmutation")
        if result.count < 2:
            result.add("Add a magic roll", "Roll the opposite side. Stop at two modifiers.", "Orb of Augmentation")
        return result.stop("Magic only. Check the rolls manually. No rare upgrade or tier validation.")
    if not pool:
        return result.stop("No verified modifier table for this base. Check the guide before spending.")
    needed = f"{target.name} · iLvl {result.level}+"
    current = db.pool_name(target, item.gear_properties)
    if not fresh and ((current and current != slug) or
                      (not current and kind in db.ARMOUR and target.name.lower() not in item.base_type.lower())):
        return result.stop("Defence base mismatch or unknown. Start with " + needed + " for the guide rolls.")
    unknown = next((g for g in missing if not g.tier), None)
    if unknown:
        result.alternative = _ring_alternative(target, pool)
        return result.stop("Unverified roll · " + unknown.name + ". Check special sources, quality or trade before spending.")
    families = [g.tier.family for g in goals if g.tier]
    if len(families) != len(set(families)):
        return result.stop("Overlapping modifier families. Check the actual rolls before spending.")
    if any(sum(g.side == side for g in goals) > 3 for side in counts):
        return result.stop("Too many target rolls on one side. Check hybrid effects before spending.")
    if not fresh and not item.item_level:
        return result.stop("Item level unknown. Copy the item again with advanced details.")
    if not fresh and item.item_level < result.level:
        result.leveling = craft_rules.leveling_target(target, goals, pool, item.item_level)
        result.note = "Item level limits mod tiers. Check the required character level separately."
        return result.stop(f"Exact guide rolls need iLvl {result.level}+. This item is iLvl {item.item_level}.")
    if re.search(r"forgemark|bloodmark|unrevealed|unidentified modifier", item.raw, re.I):
        return result.stop("Resolve pending marks or reveals first, then rescan.")
    if "fractured item" in item.raw.lower() and not any(a.fractured for a in affixes):
        return result.stop("Unknown fractured roll. Verify the locked modifier before spending.")
    if result.count != sum(counts.values()) or max(counts.values()) > (1 if item.rarity == "Magic" else 3):
        return result.stop("Cannot verify prefix and suffix slots. Check advanced modifiers before spending.")
    if item.rarity == "Normal" and result.count:
        return result.stop("Unexpected explicit roll on a normal base. Check implicit and special tags first.")
    if any(a.fractured and any(g in missing for g in a.goals) for a in affixes):
        return result.stop("A fractured mod blocks an upgrade. Keep it or start with " + needed + ".")
    if any(g.tier.source == "bloodmark" and (kind != "boots" or any(a.fractured for a in affixes))
           for g in missing):
        return result.stop("This special suffix needs an eligible unfractured base. Check trade first.")
    if any(g.tier.source.startswith("desecrated") for g in missing) and any(a.desecrated for a in affixes):
        return result.stop("An existing desecration blocks the required reveal. Check a fresh base before spending.")
    result.reason = ("Start with a normal " + needed + "." if fresh else
                     "Work on this item." if target.name.lower() in item.base_type.lower() else
                     "Similar base. Explicit rolls only. The base and implicit will still differ.")
    if missing and item.rarity != "Rare":
        checkpoint = _magic_checkpoint(result, affixes, missing, counts)
        if checkpoint:
            return checkpoint
        if item.rarity == "Normal" and not any(g.tier.source == "normal" for g in missing):
            result.add("Make magic", "Roll once, keeping room for the listed special effects. Rescan first.",
                       "Orb of Transmutation")
            return result
        if not _magic(result, item, missing, counts, item.item_level or result.level):
            return result.stop("Rescan after the first roll before proceeding to rare.")
    if missing:
        _rare(result, missing, affixes, counts, kind, prices or {}, item, pool, league)
    if reroll and not missing:
        result.add("Optional · reroll values", "Only after checking the shown tier range for " + reroll[0].name +
                   ". Rerolls all eligible values in their tiers and can lower good rolls.", "Divine Orb", risky=True)
    return result
