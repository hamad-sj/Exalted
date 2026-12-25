"""Offline crafting checks. No real clipboard, HTTP requests or currency use."""
import json
from pathlib import Path
import runpy
from unittest.mock import Mock, patch

import crafting as c
import craft_prices as cp
import gear_guide as guide
from item_parser import parse_item
import market
import overlay

fixtures = runpy.run_path(str(Path(__file__).with_name("test_gear_guide.py")))
GLOVES = guide.Target("Gloves", "gloves", "Ornate Gauntlets", False, (
    "+79 to Armour", "+78 to Evasion Rating", "+143 to maximum Life",
    "+2 to Level of all Melee Skills", "+39% to Cold Resistance",
    "Leech 8.15% of Physical Attack Damage as Life", "Adds 12 to 20 Fire damage to Attacks"), "")
BOOTS = guide.Target("Boots", "boots", "Vaal Greaves", False, (
    "25% increased Movement Speed", "+105 to maximum Life", "+31% to Cold Resistance"), "")
PLATE = guide.Target("Body", "body-armour", "Ornate Plate", False, (
    "+33% to Cold Resistance", "+217 to Armour", "109% increased Armour",
    "+226 to maximum Life", "+35% to Lightning Resistance",
    "+37% of Armour also applies to Elemental Damage"), "", ("Armour",), 80, ("fractured",))
THERMO = "+47% of Armour also applies to Elemental Damage"


def cuirass(roll, level=81):
    name = "the Titan" if "Strength" in roll else "Thermokryptance"
    return parse_item(f"Item Class: Body Armours\nRarity: Magic\nWarlord Cuirass of {name}\n"
                      f"--------\nArmour: 496\n--------\nItem Level: {level}\n--------\n"
                      f"+24% of Armour also applies to Elemental Damage (implicit)\n--------\n{roll}")


def boots(mods="", rarity="Rare", level=82):
    name = "Swift Road\n" if rarity == "Rare" else ""
    return parse_item(f"Item Class: Boots\nRarity: {rarity}\n{name}Vaal Greaves\n"
                      f"--------\nArmour: 280\n--------\nItem Level: {level}\n--------\n{mods}")


def materials(plan):
    return [name for step in plan.steps for name in step.materials]


def test_titan_test_one_prefix_before_committing_to_a_rare():
    route = c.plan(cuirass("+32 to Strength", 80), PLATE)
    assert route.count == 1 and route.suffixes == 1 and route.prefixes == 0
    assert "Strength" in route.reason and "suffix" in route.reason
    assert materials(route) == ["Orb of Augmentation"]
    assert "+226" in route.steps[0].detail
    assert any(s.materials == ("Orb of Annulment",) for s in route.options)
    two = c.plan(cuirass("+226 to maximum Life\n+32 to Strength"), PLATE)
    assert not two.steps
    assert two.options[0].materials == ("Omen of Dextral Annulment", "Orb of Annulment")
    assert "Strength" in two.options[0].detail
    locked = c.plan(cuirass("+32 to Strength (fractured)"), PLATE)
    assert not (locked.steps or locked.options)
    assert not c.plan(cuirass("+32 to Strength", 79), PLATE).steps


def test_thermokryptance_fills_suffixes_first_and_counts_only_explicit_rolls():
    route = c.plan(cuirass(THERMO), PLATE)
    assert (route.count, route.suffixes) == (1, 1)
    assert any(status == "Keep" and THERMO in line for status, line in route.mods)
    assert materials(route) == ["Orb of Augmentation", "Greater Essence of Thawing",
                                "Omen of Dextral Exaltation", "Exalted Orb", "Exalted Orb", "Exalted Orb"]
    assert "Lightning" in route.steps[2].detail
    assert all("Armour" in s.detail for s in route.steps[3:])
    assert not any("Annulment" in name for name in materials(route))


def test_choose_which_side_to_fill_using_actual_omen_costs_when_available():
    prices = {"Omen of Dextral Exaltation": 50, "Omen of Sinistral Exaltation": 3}
    route = c.plan(cuirass(THERMO), PLATE, prices=prices)
    assert materials(route).count("Omen of Sinistral Exaltation") == 2
    assert "Omen of Dextral Exaltation" not in materials(route)
    assert "Lightning" in route.steps[-1].detail
    partial = c.plan(cuirass(THERMO), PLATE, prices={"Omen of Sinistral Exaltation": .1})
    assert "Omen of Dextral Exaltation" in materials(partial)


def test_normal_item_with_implicit_starts_at_transmutation():
    item = boots("+10 to Armour (implicit)", "Normal")
    plan = c.plan(item, BOOTS)
    assert materials(plan)[:2] == ["Orb of Transmutation", "Orb of Augmentation"]
    assert plan.count == 0
    assert "Greater Essence of the Body" in materials(plan) or "Greater Essence of Thawing" in materials(plan)


def test_magic_stage_respects_existing_rolls():
    one = c.plan(boots("25% increased Movement Speed", "Magic"), BOOTS)
    two = c.plan(boots("25% increased Movement Speed\n+33% to Cold Resistance", "Magic"), BOOTS)
    assert materials(one)[0] == "Orb of Augmentation"
    assert materials(two) == ["Greater Essence of the Body"]
    assert two.count == 2


def test_hybrid_prefix_and_sided_exalt():
    item = parse_item("""Item Class: Gloves
Rarity: Rare
Dire Fist
Ornate Gauntlets
--------
Armour: 196
Evasion Rating: 186
--------
Item Level: 79
--------
{ Prefix Modifier "Durable" (Tier: 1) }
+79 to Armour
+78 to Evasion Rating
{ Prefix Modifier "Athlete's" (Tier: 1) }
+143 to maximum Life
{ Suffix Modifier "of the Ice" (Tier: 2) }
+39% to Cold Resistance""")
    plan = c.plan(item, GLOVES)
    assert (plan.count, plan.prefixes, plan.suffixes) == (3, 2, 1)
    assert materials(plan) == ["Omen of Sinistral Exaltation", "Exalted Orb", "Exalted Orb", "Exalted Orb"]
    # Two suffix Omens can still win if the prefix Omen is expensive.
    prices = {"Omen of Dextral Exaltation": 2, "Omen of Sinistral Exaltation": 10}
    assert materials(c.plan(item, GLOVES, prices=prices)).count("Omen of Dextral Exaltation") == 2


def test_mismatched_gloves_need_new_base_before_spending():
    raw = fixtures["BOOTS"].replace("Boots", "Gloves").replace("Iron Greaves", "Knightly Mitts")
    item = parse_item(raw.replace("Item Level:", "Armour: 279\nItem Level:"))
    plan = c.plan(item, GLOVES)
    assert not materials(plan) and "Ornate Gauntlets" in plan.reason
    assert "Orb of Transmutation" in materials(c.plan(item, GLOVES, fresh=True))


def test_locked_and_unique_cannot_be_rolled_into_rare():
    target = guide.Target("Off Hand", "towershield", "Chernobog's Pillar", True, ("+40% to Fire Resistance",), "")
    plan = c.plan(parse_item(fixtures["SHIELD"]), target)
    assert "corrupted" in plan.reason.lower() and not materials(plan)
    for flag in ("Mirrored", "Corrupted", "Unidentified"):
        assert not materials(c.plan(boots("25% increased Movement Speed\n--------\n" + flag), BOOTS))
    assert not materials(c.plan(boots(), target))


def test_full_rare_removal_respects_locked_affixes():
    mods = """{ Prefix Modifier "A" }
25% increased Movement Speed
{ Prefix Modifier "B" }
+115 to maximum Life
{ Prefix Modifier "C" }
+100 to Armour
{ Suffix Modifier "D" }
+15% to Fire Resistance
{ Suffix Modifier "E" }
+24% to Lightning Resistance
{ Suffix Modifier "F" }
+15 to Strength"""
    plan = c.plan(boots(mods), BOOTS)
    assert plan.count == 6 and materials(plan)[:2] == ["Omen of Dextral Annulment", "Orb of Annulment"]
    assert "Exalted Orb" in materials(plan)
    locked = c.plan(boots(mods.replace('Suffix Modifier', 'Fractured Suffix Modifier')), BOOTS)
    assert not materials(locked)
    desecrated = c.plan(boots(mods.replace("15 to Strength", "15 to Strength (desecrated)")), BOOTS)
    assert materials(desecrated)[:2] == ["Omen of Light", "Orb of Annulment"]


def test_keep_finished_item_and_do_not_divine_across_tiers():
    mods = "25% increased Movement Speed\n+115 to maximum Life\n+32% to Cold Resistance"
    assert not materials(c.plan(boots(mods), BOOTS))
    assert "Divine Orb" not in materials(c.plan(boots(mods.replace("+32%", "+16%")), BOOTS))
    assert "Divine Orb" in materials(c.plan(boots(mods.replace("+115", "+102")), BOOTS))
    assert not materials(c.plan(boots("", "Normal", 10), BOOTS))


def test_cost_unknown_is_not_zero():
    quotes = cp.Quotes({"Exalted Orb": 1.0, "Chaos Orb": 12.4}, 300, "Cached")
    assert quotes.total(["Exalted Orb"] * 3 + ["Chaos Orb"]) == 15.4
    assert quotes.total(["Exalted Orb", "Missing"]) is None


def test_live_quotes_only_send_league_and_categories():
    rows = {"core": {"rates": {"exalted": 300}}, "items": [
        {"id": "transmute", "name": "Orb of Transmutation"}],
        "lines": [{"id": "transmute", "primaryValue": .001}]}
    with patch.object(market, "request", return_value=(json.dumps(rows).encode(), {})) as request:
        book = cp.PriceBook("Test League")
        result = book.fetch(["Orb of Transmutation"])
        assert result.total(["Orb of Transmutation"] * 2) == .6
        book.fetch(["Orb of Transmutation"])
        request.assert_called_once()
        assert request.call_args.args[0] == market.PREFIX + "exchange/current/overview?league=Test+League&type=Currency"


def test_improve_uses_selected_target():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.guide = guide.Build("", "Guide", "Stage", (BOOTS,))
    app.show, app.improve = Mock(), Mock()
    item = boots("25% increased Movement Speed")
    app._gear_check(item)
    dict(app.show.call_args.kwargs["actions"])["Improve"]()
    assert app.improve.call_args.args[:2] == (item, BOOTS)


def test_oro_gloves_and_recipe_costs():
    import dataclasses
    import craft_catalog as db
    target = dataclasses.replace(GLOVES, defences=("Armour", "Evasion Rating"),
                                 origins=("",) * 6 + ("desecrated",))
    item = parse_item(fixtures["SORROW_VISE"])
    current = c.plan(item, target)
    assert current.count == 6 and current.level == 71 and not current.steps
    assert "defence base" in current.reason.lower()
    new = c.plan(item, target, True)
    assert len(new.mods) == 6 and len(new.steps) == 6
    assert new.steps[-1].materials == ("Preserved Rib",)
    assert all("Body" not in mat for mat in materials(new))
    assert "Well of Souls" in new.steps[-1].detail
    assert "Greater Exalted Orb" in [s.materials[-1] for s in new.options]
    rows = db.bundled("Gloves_str_dex")
    assert set(rows) == set(db.unpack(db.pack(rows)))


def test_oro_boots_bloodmark_and_special_essence():
    import dataclasses
    target = dataclasses.replace(BOOTS, mods=BOOTS.mods + ("Immune to Chill",))
    current = boots("25% increased Movement Speed\n+115 to maximum Life\n+33% to Cold Resistance\n+12 to Strength")
    route = c.plan(current, target)
    assert materials(route) == ["Bloodvial of Eldra"] and "Strength" in route.steps[0].detail
    current.explicit_mods[-1] = "+15 to Strength"
    current.affix_info[-1] = dataclasses.replace(current.affix_info[-1], fractured=True)
    assert not materials(c.plan(current, target))
    assert c.replacement("Essence of Hysteria") and c.replacement("Swift Alloy")
    assert not c.replacement("Greater Essence of the Body")


def test_full_rare_with_keep_and_blocking_mod_is_not_blindly_annulled():
    item = boots("25% increased Movement Speed\n+115 to maximum Life\n"
                 "+16% to Cold Resistance\n+15% to Fire Resistance\n+15 to Strength")
    plan = c.plan(item, BOOTS)
    assert not plan.steps
    assert any("Incurable Hide" in option.materials for option in plan.options)
    assert "Scarlet Hide" not in str(plan)
    assert any("Orb of Annulment" in option.materials for option in plan.options)
    assert all(opt.risky for opt in plan.options)


def test_unsupported_and_unknown_rolls_stop_before_spending():
    import dataclasses
    target = dataclasses.replace(BOOTS, mods=("+900 to maximum Life",))
    assert "Unverified" in c.plan(boots("", "Normal"), target).reason
    assert not materials(c.plan(boots("An unknown effect"), BOOTS))
    assert not materials(c.plan(boots("Unrevealed Desecrated Modifier"), BOOTS))
    assert not materials(c.plan(boots("25% increased Movement Speed"), BOOTS, pool=()))


def test_rate_limit_and_missing_quotes_do_not_fake_live_prices():
    import time
    import urllib.error
    cached = {"core": {"rates": {"exalted": 250}}, "items": [{"id": "ann", "name": "Orb of Annulment"}],
              "lines": [{"id": "ann", "primaryValue": .25}]}
    with patch.object(market, "cached", return_value=(cached, time.time() - 3600)), \
            patch.object(market, "request", side_effect=urllib.error.HTTPError(
                "url", 429, "", {"Retry-After": "120"}, None)) as request:
        book = cp.PriceBook("League")
        names = ["Orb of Annulment", "Omen of Light"]
        quotes = book.fetch(names)
        book.fetch(names)
        request.assert_called_once()
        assert "Cached" in quotes.status and quotes.total(names) is None
        assert quotes.total(names[:1]) == 62.5
        assert quotes.format(.0003) == "<0.001 ex"


def test_improve_native_navigation_and_async_prices():
    from tempfile import TemporaryDirectory
    import game
    import sys
    import time
    import tkinter as tk
    if sys.platform != "win32":
        from unittest import SkipTest
        raise SkipTest("Requires Windows")

    with TemporaryDirectory() as tmp, patch.object(overlay, "APP_DIR", Path(tmp)), \
            patch.object(overlay.Overlay, "_prewarm"), patch.object(overlay, "LootTracker"), \
            patch.object(game, "foreground", return_value=1), \
            patch.object(cp.PriceBook, "fetch", return_value=cp.Quotes({
                "Orb of Transmutation": .2, "Orb of Augmentation": .3, "Greater Essence of the Body": 2
            }, 300, "Live · 0m ago")):
        app = overlay.Overlay(dict(overlay.DEFAULT_CONFIG))
        errors = []
        app.root.report_callback_exception = lambda *args: errors.append(args)
        app.root.attributes("-alpha", 0)

        def click(name):
            widgets = [*app.footer.winfo_children(),
                       *(w for bar in (app.guide_table or app.body).winfo_children() for w in bar.winfo_children())]
            next(w for w in widgets if isinstance(w, tk.Button) and w["text"] == name).invoke()
            app.root.update()
            assert not errors, errors

        def labels():
            return [w["text"] for w in app.guide_table.winfo_children() if isinstance(w, tk.Label)]

        try:
            app.guide = guide.Build("", "Guide", "Stage", (BOOTS,))
            app._gear_check(boots("", "Normal"))
            app.root.update()
            click("Improve")
            click("General")
            assert any("Orb of Transmutation" in text for text in labels())
            click("Back")
            click("Improve")
            click("My build")
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not any("2.5 ex" in s for s in labels()):
                app.root.update()
                time.sleep(.015)
            assert not errors, errors
            assert any("2.5 ex" in s for s in labels()), labels()
            click("Mods")
            assert "Aim" in labels()
            click("Materials")
            assert any("Greater Essence of the Body" in s for s in labels())
            click("Fresh base")
            assert any("New normal base" in s for s in labels())
            click("Current item")
            click("Back")
            time.sleep(.12)
            app.root.update()
            assert "Explicit modifier" in labels()
            app.guide = guide.Build("", "Guide", "Stage", (PLATE,))
            app._craft_prices.fetch.return_value = cp.Quotes({
                "Orb of Augmentation": .25, "Greater Essence of Thawing": 1.5, "Exalted Orb": 1,
                "Omen of Dextral Exaltation": 40, "Omen of Sinistral Exaltation": 5
            }, 300, "Live · 0m ago")
            app._gear_check(cuirass(THERMO))
            app.root.update()
            click("Improve")
            click("My build")
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not any("14.75 ex" in s for s in labels()):
                app.root.update()
                time.sleep(.015)
            assert any("14.75 ex" in s for s in labels()), labels()
            assert not any("Perfect Exalted Orb" in s for s in labels())
            click("Options")
            assert any("Perfect Exalted Orb" in s for s in labels())
            click("Mods")
            assert any("+24%" in s for s in labels()) and "Implicit" in labels()
            assert any("+47%" in s for s in labels()) and "Keep" in labels()
            click("Back")
            click("Improve")
            click("My build")
            app.hide()
            time.sleep(.12)
            app.root.update()
            assert app.root.state() == "withdrawn" and not errors, errors
        finally:
            app.root.destroy()



def test_ring_preview_never_silently_rewrites_the_guide():
    item = parse_item("Item Class: Rings\nRarity: Normal\nGold Ring\n--------\nItem Level: 82")
    original = guide.Target("Ring", "ring", "Gold Ring", False,
                            ("+225 to maximum Life", "Adds 1 to 202 Lightning Damage", "+16% to Chaos Resistance"), "")
    route = c.plan(item, original)
    assert not route.steps and route.alternative
    assert route.alternative.mods[:2] == ("+139 to maximum Life", "Adds 1 to 71 Lightning Damage to Attacks")
    assert original.mods[0] == "+225 to maximum Life"
    assert materials(c.plan(item, route.alternative))[0] == "Orb of Transmutation"


def test_advanced_implicit_and_guide_metadata_survive():
    item = boots("{ Implicit Modifier }\n+10 to Armour", "Normal")
    assert item.implicit_mods == ["+10 to Armour"] and c.plan(item, BOOTS).count == 0
    piece = fixtures["piece"]()
    piece["commonItem"]["stats"] = [{"name": "Armour", "value": 123}, {"name": "Item Level", "value": "81"}]
    piece["commonItem"]["explicitDescriptions"][0]["modifiers"] = ["fractured"]
    target = guide.parse(fixtures["page"]({"boots": piece}), fixtures["URL"]).items[0]
    assert (target.defences, target.level, target.origins[0]) == (("Armour",), 81, "fractured")


def test_rare_alloy_and_magic_special_source_are_distinct():
    import dataclasses
    target = dataclasses.replace(BOOTS, mods=("+10 to Spirit",))
    pool = [c.db.Tier("P", "Spirit", 45, ("#tospirit",), (((10, 12),),), "Mystic Alloy")]
    route = c.plan(boots('{ Prefix Modifier "Spare" }\n+100 to Armour'), target, pool=pool)
    assert materials(route) == ["Omen of Sinistral Crystallisation", "Mystic Alloy"]
    assert route.steps[0].risky
    normal = c.plan(boots("", "Normal"), target, pool=pool)
    assert materials(normal) == ["Orb of Transmutation"]
