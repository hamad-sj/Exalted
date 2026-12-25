"""The planner sees the hovered item, never the Mobalytics equipment list."""
import re
from unittest.mock import Mock

import craft_prices
import gear_guide
import general_craft
from item_parser import parse_item
import overlay


HYBRID = """{ Prefix Modifier "Shelled" (Tier: 2) }
+65 to Armour
34% increased Armour"""
FURRING = """{ Suffix Modifier "of Furring" (Tier: 2) }
+43% of Armour also applies to Elemental Damage"""
MAGIC = HYBRID + "\n" + FURRING
FULL = MAGIC + """
{ Suffix Modifier (Tier: 1) }
35% reduced Attribute Requirements
{ Suffix Modifier (Tier: 3) }
+31% to Fire Resistance
{ Prefix Modifier (Tier: 7) }
14 to 22 Physical Thorns damage
{ Prefix Modifier (Tier: 4) }
76% increased Armour"""
WARLORD = """{ Prefix Modifier (Tier: 1) }
+80 to Armour
39% increased Armour
{ Prefix Modifier (Tier: 1) }
+235 to maximum Life
{ Suffix Modifier (Tier: 1) }
+47% of Armour also applies to Elemental Damage
{ Prefix Modifier (Tier: 1) }
149 to 177 Physical Thorns damage
{ Suffix Modifier (Tier: 3) }
+34% to Cold Resistance"""


def chest(mods=MAGIC, rarity="Magic", level=75):
    name = "Oblivion Guardian\n" if rarity == "Rare" else ""
    return parse_item(f"Item Class: Body Armours\nRarity: {rarity}\n{name}Abyssal Cuirass\n"
                      f"--------\nArmour: 851\n--------\nItem Level: {level}\n--------\n{mods}")


def test_magic_armour_keeps_hybrid_and_conversion_and_adds_life():
    plan = general_craft.plan(chest())
    assert (plan.count, plan.prefixes, plan.suffixes) == (2, 1, 1)
    assert len(plan.mods) == 2 and all(status == "Keep" for status, _ in plan.mods)
    assert plan.steps[0].materials == ("Greater Essence of the Body",)
    assert "120–139" in plan.steps[0].detail and "Life" in plan.reason
    assert "226" not in str(plan) and "Ornate" not in str(plan)
    assert any(s.materials == ("Regal Orb",) and "200–224" in s.detail for s in plan.options)
    assert general_craft.plan(chest(HYBRID)).steps[0].materials == ("Orb of Augmentation",)
    assert general_craft.plan(chest("", "Normal")).steps[0].materials == ("Orb of Transmutation",)


def test_oblivion_guardian_replaces_only_thorns_and_explains_risk():
    item = chest(FULL, "Rare")
    route = general_craft.plan(item)
    assert (route.prefixes, route.suffixes) == (3, 3)
    assert [s for s in route.mods if s[0] == "Replace"] == [("Replace", "14 to 22 Physical Thorns damage")]
    assert "Life" in route.reason and "Thorns" in route.reason
    assert not route.steps and "200–224" in route.reason
    assert "Scarlet Hide" not in str(route) and "Gnawed Rib" not in str(route)
    methods = {m.materials:m for m in route.repairs}
    assert "permanently" in methods[("Incurable Hide",)].risk
    rib = methods[("Omen of Sinistral Necromancy","Preserved Rib")]
    assert "76%" in rib.risk and "+65" in rib.risk and "Well of Souls" in rib.steps[-1]
    assert "19" in methods[("Omen of Whittling","Chaos Orb")].risk
    assert "Incurable Hide" not in str(general_craft.plan(item, league="Standard"))
    fractured = chest(FULL.replace("+31% to Fire Resistance", "+31% to Fire Resistance (fractured)"), "Rare")
    assert not general_craft.plan(fractured).repairs
    assert "Incurable Hide" not in str(general_craft.plan(chest(FULL.replace(
        "14 to 22 Physical Thorns damage", "14 to 22 Physical Thorns damage (desecrated)"), "Rare")))


def test_warlord_only_open_suffix():
    plan = general_craft.plan(chest(WARLORD, "Rare", 81))
    assert plan.count == 5 and plan.steps[0].materials == ("Exalted Orb",)
    assert "suffix" in plan.reason and "Resistance" in plan.reason
    assert "Cold" not in plan.reason and "Life" not in plan.reason
    assert len(plan.steps) == 1


def test_general_guardrails():
    for flag in ("Corrupted", "Unidentified", "Mirrored", "Fractured Item", "Unrevealed Modifier"):
        item = chest(FULL + "\n--------\n" + flag, "Rare")
        assert not general_craft.plan(item).steps
    assert not general_craft.plan(chest("Unknown effect")).steps
    assert not general_craft.plan(chest(), pool=()).steps
    assert not general_craft.plan(chest(MAGIC, "Unique")).steps
    already_life = chest(MAGIC.replace(HYBRID, '{ Prefix Modifier (Tier: 2) }\n+203 to maximum Life'))
    assert "Essence of the Body" not in str(general_craft.plan(already_life))


def test_entry_works_for_both_hotkeys_with_or_without_a_matching_guide():
    item = chest()
    target = gear_guide.Target("Body", "body-armour", "Ornate Plate", False, ("+226 to maximum Life",), "")
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.show, app.edit_guide, app.cfg = Mock(), Mock(), dict(overlay.DEFAULT_CONFIG)
    for build in (None, gear_guide.Build("", "Test", "Test", ()), gear_guide.Build("", "Test", "Test", (target,))):
        app.guide = build
        for hotkey in (False, True):
            app._finish_copy(item.raw, guide=hotkey)
            dict(app.show.call_args.kwargs["actions"])["Improve"]()
            options = dict(app.show.call_args.kwargs["actions"])
            assert ("My build" in options) == bool(build and build.items)
            options["General"]()
            view = app.show.call_args.kwargs["comparison"]
            assert view.target is None and view.route == general_craft.plan(item)
            assert isinstance(view.book, craft_prices.PriceBook)
            assert "Fresh base" not in dict(app.show.call_args.kwargs["actions"])
            if "My build" in options:
                options["My build"]()
                assert app.show.call_args.kwargs["comparison"].target == target
                assert not app.show.call_args.kwargs["comparison"].route.steps
    app.edit_guide.assert_not_called()


def test_plain_tooltip_only_merges_a_hybrid_when_the_slots_force_it():
    for mods, rarity, level, expected in [(MAGIC, "Magic", 75, 2), (FULL, "Rare", 75, 6),
                                           (WARLORD, "Rare", 81, 5)]:
        plain = re.sub(r"{.*?}\n", "", mods)
        route = general_craft.plan(chest(plain, rarity, level))
        assert route.count == expected and (route.steps or route.repairs), route
    # Two different explicit headers remain authoritative even with a matching pair.
    separated = HYBRID.replace("34%", '{ Prefix Modifier "Other" }\n34%')
    assert not general_craft.plan(chest(separated)).steps


def test_thorns_have_a_single_label_and_a_range():
    target = gear_guide.Target("Body", "body-armour", "Plate", False, (), "")
    comparison = gear_guide.compare(chest(FULL, "Rare"), target)
    thorns = next(row for row in comparison.rows if "Thorns" in row.label)
    assert thorns.label == "Physical Thorns damage" and thorns.actual == "14–22"
