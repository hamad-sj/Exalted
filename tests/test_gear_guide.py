import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import game
import gear_guide as guide
import overlay
from item_parser import parse_item

URL = "https://mobalytics.gg/poe-2/builds/test?ws-ngf5-abc=activeVariantId%2Cend"
TRADE = "https://pathofexile2.com/trade/search/poe2/Standard/H4sIA_Test-123"
BOOTS = """Item Class: Boots
Rarity: Rare
Doom Road
Iron Greaves
--------
Item Level: 78
--------
+130(120-140) to maximum Life
20% increased Movement Speed
Immune to Chill
+15% to Fire Resistance"""


def piece(name="Vaal Greaves", kind="boots", mods=None, link=TRADE):
    if mods is None:
        mods = ["+100 to maximum Life", "25% increased Movement Speed",
                "Immune to Chill", "+40% to Cold Resistance"]
    return {"commonItem": {"name": name, "itemClassSlug": kind, "isUnique": False,
                           "explicitDescriptions": [{"description": m} for m in mods],
                           "poe2TradeRequest": {"url": link}}}


def page(equipment=None):
    variants = [{"id": "first", "equipment": {"boots": piece("First")}},
                {"id": "end", "equipment": equipment if equipment is not None else {"boots": piece()}}]
    doc = {"data": {"name": "Duelist", "buildVariants": {"values": variants}},
           "content": [{"data": {"childrenVariants": [{"id": "end", "title": "Endgame"}]}}]}
    data = [{"game": {"documents": {"userGeneratedDocumentBySlug": {"data": doc}}}}]
    state = {"poe2State": {"apollo": {"graphqlV2": {"queries": [{}, {"state": {"data": data}}]}}}}
    return "<script>window.__PRELOADED_STATE__=" + json.dumps(state).replace("/", "\\u002F") + ";</script>"


def rejects(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError("Unexpectedly accepted invalid input")


def test_variant_and_exact_trade_link():
    build = guide.parse(page(), URL)
    assert build.variant == "Endgame" and build.name == "Duelist"
    assert build.items[0].name == "Vaal Greaves" and build.items[0].trade == TRADE
    assert guide.parse(page(), URL.split("?")[0]).items[0].name == "First"
    rejects(guide.parse, page(), URL + "unknown")
    rejects(guide.parse, page({}), URL)
    rejects(guide.parse, "<html>blocked</html>", URL)
    rejects(guide.parse, "window.__PRELOADED_STATE__={broken}", URL)


def test_only_public_build_and_trade_urls():
    for bad in ["http://mobalytics.gg/poe-2/builds/a", URL.replace(".gg", ".gg@evil.org"),
                URL.replace("builds", "other"), URL + "\n", URL.replace("test", "..")]:
        rejects(guide.validate_url, bad)
    for bad in [TRADE.replace(".com", ".com.bad.org"), "javascript:alert(1)",
                TRADE.replace("trade/search", "login"), TRADE + "\\x", None]:
        assert not guide.parse(page({"boots": piece(link=bad)}), URL).items[0].trade


def test_download_cache_and_failed_reimport():
    with TemporaryDirectory() as tmp, patch("urllib.request.build_opener") as opener:
        path = Path(tmp) / "guide.json"
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = page().encode()
        build = guide.import_build(URL, path)
        assert guide.load(path) == build
        response.read.return_value = b"x" * (guide.MAX_PAGE + 1)
        rejects(guide.import_build, URL, path)
        assert guide.load(path) == build
        path.write_text("not JSON")
        assert guide.load(path) is None
        path.write_text("[]")
        assert guide.load(path) is None


def test_scoring_missing_equal_better_worse_and_extra():
    result = guide.compare(parse_item(BOOTS), guide.parse(page(), URL).items[0])
    assert [r.status for r in result.rows] == ["Better", "Worse", "Equal", "Missing", "Extra"]
    assert result.score == 70
    assert result.rows[0].actual == "+130" and result.rows[0].goal == "+100"
    assert result.rows[3].actual == "—"
    assert result.worst == "Cold Resistance"


def test_ranges_penalties_and_mod_reuse():
    mods = ["Adds 12 to 22 Fire Damage", "10% reduced maximum Life",
            "12% reduced Attribute Requirements", "Gain 1 Charge every 3 seconds",
            "+50 to maximum Life", "+60 to maximum Life"]
    raw = BOOTS.split("+130")[0] + "\n".join([
        "Adds 10 to 30 Fire Damage", "5% reduced maximum Life",
        "20% reduced Attribute Requirements", "Gain 1 Charge every 4 seconds",
        "+70 to maximum Life"])
    target = guide.parse(page({"boots": piece(mods=mods)}), URL).items[0]
    result = guide.compare(parse_item(raw), target)
    assert [r.status for r in result.rows] == ["Better", "Better", "Better", "Worse", "Better", "Missing"]
    assert guide.compare(parse_item(BOOTS.split("+130")[0]), target).score == 0


def test_slot_matching_sets_and_rings():
    equipment = {"leftRing": piece("Gold Ring", "ring"), "rightRing": piece("Coral Ring", "ring"),
                 "mainHand": {"set1": piece("Blade", "two-hand-sword"),
                              "set2": piece("Club", "two-hand-mace")},
                 "offHand": {"set1": piece("Tower", "towershield"), "set2": {"commonItem": None}},
                 "body": piece("Plate", "body-armour"), "priorityList": []}
    build = guide.parse(page(equipment), URL)
    for kind, names in [("Rings", ["Coral Ring", "Gold Ring"]), ("Two Hand Swords", ["Blade"]),
                        ("Two Hand Maces", ["Club"]), ("Shields", ["Tower"]),
                        ("Body Armours", ["Plate"]), ("Boots", [])]:
        item = parse_item(BOOTS.replace("Boots", kind).replace("Iron Greaves", "Coral Ring"))
        assert [t.name for t in guide.targets(build, item)] == names


def test_guide_hotkey_and_price_routing():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app._busy, app.root, app.show, app.ninja, app.loot = False, Mock(), Mock(), Mock(), Mock()
    app.guide = guide.parse(page(), URL)
    app.cfg = dict(overlay.DEFAULT_CONFIG)
    assert overlay.HOTKEY_DEFAULTS["hotkey_guide"] == "ctrl+g"
    with patch.object(game, "copy_item") as copy, patch.object(game, "foreground", return_value=0) as fg:
        app.guide_check()
        copy.assert_not_called()
        fg.return_value = 1
        app.guide_check()
        copy.assert_called_once()
        assert copy.call_args.kwargs["confirm_unowned"] is False
        copy.call_args.args[1](BOOTS.replace("Rare", "Unique"))
    assert app.show.call_args.kwargs["comparison"].score == 70
    with patch.object(overlay.webbrowser, "open") as opened:
        dict(app.show.call_args.kwargs["actions"])["Find on trade"]()
        opened.assert_called_once_with(TRADE)
    for rarity in ("Rare", "Magic", "Normal"):
        app._finish_copy(BOOTS.replace("Rare", rarity))
        assert app.show.call_args.kwargs["comparison"].score == 70
    app.ninja.prices.assert_not_called()
    app.loot.add.assert_not_called()
    assert not app._busy


RARE = """Item Class: Body Armours
Rarity: Rare
Oblivion Hide
Colosseum Plate
--------
Armour: 1200 (augmented)
Sockets: S S
--------
Item Level: 82
--------
+12% to Fire Resistance (rune)
--------
+10 to Strength (implicit)
--------
+110(101-120) to maximum Life
+36% to Lightning Resistance
--------
Note: ignore this"""


def test_parser_keeps_properties_and_sockets_separate():
    i = parse_item(RARE)
    assert i.socket_mods == ["+12% to Fire Resistance"]
    assert i.implicit_mods == ["+10 to Strength"]
    assert i.gear_properties == {"Armour": "1200"}
    assert i.explicit_mods == ["+110 to maximum Life", "+36% to Lightning Resistance"]


def test_unique_flavour_is_not_an_implicit_or_extra_mod():
    raw = """Item Class: Two Hand Swords
Rarity: Unique
Oro's Sacrifice
Heavy Blade
--------
Item Level: 82
--------
No Physical Damage
Adds 263 to 389 Fire Damage
18% increased Attack Speed
--------
A line of flavour text.
--------
Corrupted"""
    item = parse_item(raw)
    assert item.explicit_mods == ["No Physical Damage", "Adds 263 to 389 Fire Damage",
                                  "18% increased Attack Speed"]
    assert item.corrupted


def test_extra_and_empty_targets_do_not_fake_perfect_score():
    target = guide.parse(page({"boots": piece(mods=[])}), URL).items[0]
    assert guide.compare(parse_item(BOOTS), target).score is None
    target = guide.parse(page({"boots": piece(mods=["+500 to maximum Life"])}), URL).items[0]
    item = parse_item(BOOTS.replace("+130", "+499"))
    assert guide.compare(item, target).score == 99


def test_explicit_and_rune_bonuses_stay_separate():
    target = guide.parse(page({"body": piece("Plate", "body-armour",
                         ["+12% to Fire Resistance", "+10 to Strength", "+110 to maximum Life"])}), URL)
    result = guide.compare(parse_item(RARE), target.items[0])
    assert [r.status for r in result.rows] == ["Missing", "Missing", "Equal", "Extra"]


def test_trade_button_follows_switched_ring_and_never_opens_untrusted_urls():
    build = guide.parse(page({"leftRing": piece("Gold Ring", "ring"),
                              "rightRing": piece("Coral Ring", "ring", link=TRADE + "xyz")}), URL)
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.guide, app.show = build, Mock()
    app._gear_check(parse_item(BOOTS.replace("Boots", "Rings")))
    with patch.object(overlay.webbrowser, "open") as opened:
        actions = dict(app.show.call_args.kwargs["actions"])
        actions["Next slot (1/2)"]()
        dict(app.show.call_args.kwargs["actions"])["Find on trade"]()
        opened.assert_called_once_with(TRADE + "xyz")
        app.guide = guide.parse(page({"boots": piece(link="https://other.example/")}), URL)
        app._gear_check(parse_item(BOOTS))
        actions = dict(app.show.call_args.kwargs["actions"])
        assert "Find on trade" not in actions
        actions["Open build"]()
        opened.assert_called_with(URL)


def test_unowned_copy_preserves_guide_mode_for_uniques():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.guide = guide.parse(page(), URL)
    app.show, app.ninja, app.loot = Mock(), Mock(), Mock()
    with patch.object(game, "paste_unowned_item", return_value=BOOTS.replace("Rare", "Unique")):
        app._finish_copy("", "unowned", 16, guide=True)
        dict(app.show.call_args.kwargs["actions"])["Paste copied item"]()
        assert app.show.call_args.kwargs["comparison"].score == 70
        app.ninja.prices.assert_not_called()


def test_unknown_slot_unidentified_and_no_build():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.guide = guide.parse(page(), URL)
    app.show, app.edit_guide = Mock(), Mock()
    app._finish_copy(BOOTS.replace("Boots", "Helmets"), guide=True)
    assert "No Helmets" in app.show.call_args.args[1]
    app._finish_copy(BOOTS + "\n--------\nUnidentified", guide=True)
    assert "Identify" in app.show.call_args.args[1]
    app.guide = None
    app._finish_copy(BOOTS)
    actions = dict(app.show.call_args.kwargs["actions"])
    assert "Improve" in actions
    actions["Link build"]()
    app.edit_guide.assert_called_once()


def test_native_table_and_reimport():
    """Real Tk widgets with simulated game focus, no network and an isolated cache."""
    import sys
    import time
    import tkinter as tk
    if sys.platform != "win32":
        from unittest import SkipTest
        raise SkipTest("Requires Windows")
    with TemporaryDirectory() as tmp, patch.object(overlay, "APP_DIR", Path(tmp)), \
            patch.object(overlay.Overlay, "_prewarm"), patch.object(overlay, "LootTracker"), \
            patch.object(game, "foreground", return_value=1), \
            patch("urllib.request.build_opener") as opener:
        app = overlay.Overlay(dict(overlay.DEFAULT_CONFIG))
        errors = []
        app.root.report_callback_exception = lambda *args: errors.append(args)
        try:
            app.root.attributes("-alpha", 0)
            app.guide = guide.parse(page(), URL)
            app._finish_copy(BOOTS, guide=True)
            app.root.update()
            assert not errors, errors
            cells = {w["text"]: w["fg"] for w in app.guide_table.winfo_children()}
            assert cells["Better"] == "#83df9c" and cells["Worse"] == "#ff8b80"
            assert cells["Missing"] and "70/100" in app.title_lbl["text"]
            assert not app.trade_btn.winfo_ismapped()
            assert "General" in app.title_lbl["text"]
            for button, expected in [("Score details", "Strength"), ("Back", "Explicit modifier")]:
                next(w for w in app.footer.winfo_children() if w["text"] == button).invoke()
                app.root.update()
                assert not errors, errors
                assert expected in [w["text"] for w in app.guide_table.winfo_children()]
            app.show("Regular panel", "Currency")
            app.root.update()
            assert app.guide_table is None and app.body.winfo_ismapped()
            assert app.trade_btn.winfo_ismapped()
            app.edit_guide()
            win = app._build_win
            win.attributes("-alpha", 0)
            win.update()
            save = next(w for c in win.winfo_children() for w in c.winfo_children()
                        if isinstance(w, tk.Button) and w["text"] == "Import build")
            response = opener.return_value.open.return_value.__enter__.return_value
            for raw in (b"invalid", page().encode()):
                response.read.return_value = raw
                save.invoke()
                deadline = time.monotonic() + 4
                while str(save["state"]) == "disabled" and time.monotonic() < deadline:
                    win.update()
                    time.sleep(.01)
                assert not errors, errors
                assert str(save["state"]) == "normal"
                assert app.guide_path.exists() == (raw != b"invalid")
            assert guide.load(app.guide_path) == app.guide
        finally:
            app.root.destroy()


SORROW_VISE = """Item Class: Gloves
Rarity: Rare
Sorrow Vise
Knightly Mitts
--------
Armour: 279 (augmented)
--------
Item Level: 80
--------
{ Rune Modifier — Elemental, Fire, Resistance }
+18% to Fire Resistance (rune)
--------
{ Prefix Modifier "Humming" (Tier: 9) — Damage, Elemental, Lightning, Attack }
Adds 1 to 4 Lightning Damage to Attacks
{ Prefix Modifier "Incinerating" (Tier: 3) — Damage, Elemental, Fire, Attack }
Adds 17 to 28 Fire Damage to Attacks
{ Prefix Modifier "Plated" (Tier: 3) — Armour }
+117(110-120) to Armour
{ Suffix Modifier "of Raiding" (Tier: 2) }
11% increased Rarity of Items found
{ Suffix Modifier "of the Narwhal" (Tier: 6) — Elemental, Cold, Resistance }
+16% to Cold Resistance
{ Suffix Modifier "of Regrowth" (Tier: 2) — Life, Attack }
Gain 4 Life per Enemy Hit with Attacks"""


def test_advanced_glove_headers_do_not_appear_as_extra_stats():
    item = parse_item(SORROW_VISE.replace("\n", "\r\n"))
    target = piece("Ornate Gauntlets", "gloves", [
        "+79 to Armour", "+78 to Evasion Rating", "+143 to maximum Life",
        "+2 to Level of all Melee Skills", "+39% to Cold Resistance",
        "Leech 8.15% of Physical Attack Damage as Life", "Adds 12 to 20 Fire damage to Attacks"])
    result = guide.compare(item, guide.parse(page({"gloves": target}), URL).items[0])
    assert result.score == 34
    assert [row.actual for row in result.rows if row.status == "Extra"] == ["1–4", "11%", "4"]
    assert len(item.explicit_mods) == 6 and not item.implicit_mods
    assert item.socket_mods == ["+18% to Fire Resistance"]


def test_advanced_implicit_header_keeps_only_real_rolls():
    raw = BOOTS.replace("+130", "{ Implicit Modifier — Life }\n+25 to maximum Life (implicit)\n"
                        "--------\n{ Prefix Modifier \"Healthy\" (Tier: 2) }\n+130")
    item = parse_item(raw)
    assert item.implicit_mods == ["+25 to maximum Life"]
    assert item.explicit_mods == parse_item(BOOTS).explicit_mods


SHIELD = """Item Class: Tower Shields
Rarity: Unique
Chernobog's Pillar
Blacksteel Tower Shield
--------
Quality: +20%
Block Chance: 29%
Armour: 516 (augmented)
--------
Item Level: 80
--------
15% increased Block Chance (rune)
--------
Grants Skill: Raise Shield
--------
124(100-150)% increased Armour
Gain 1% of Damage as Fire Damage per 1% Chance to Block
+41% to Fire Resistance
+29% to Chaos Resistance
+162 to Stun Threshold
--------
Corrupted
--------
Fire dances with those who doubt
Licks the skin and flesh from the fearful
Where there is no fear
There is no flame"""


def test_chernobogs_pillar_ignores_unpunctuated_lore():
    shield = piece("Chernobog's Pillar", "towershield", [
        "101% increased Armour", "Gain 1% of damage as Fire damage per 1% Chance to Block",
        "+40% to Fire Resistance", "+23% to Chaos Resistance", "+190 to Stun Threshold"])
    shield["commonItem"]["isUnique"] = True
    build = guide.parse(page({"offHand": {"set1": shield}}), URL)
    for raw in (SHIELD, SHIELD.replace("Corrupted\n--------\n", "")):
        item = parse_item(raw.replace("\n", "\r\n"))
        target, = guide.targets(build, item)
        result = guide.compare(item, target)
        assert result.score == 97, result
        assert [row.status for row in result.rows] == ["Better", "Equal", "Better", "Better", "Worse"]
        assert result.worst == "Stun Threshold"
        assert not item.implicit_mods and item.socket_mods == ["15% increased Block Chance"]
        assert item.corrupted == ("Corrupted" in raw)


def test_unique_lore_after_corruption_can_contain_numbers():
    raw = SHIELD.split("Fire dances")[0] + "In the year 123\n--------\nMirrored"
    item = parse_item(raw)
    assert item.corrupted and item.mirrored
    assert len(item.explicit_mods) == 5 and item.explicit_mods[0] == "124% increased Armour"


def test_unique_keeps_nonnumeric_mods_and_untagged_implicit():
    raw = SHIELD.split("15% increased")[0] + """15% increased Block Chance
--------
{ Unique Modifier }
Immune to Chill
No Physical Damage
--------
A shield of legend
Shining in the night"""
    item = parse_item(raw)
    assert item.implicit_mods == ["15% increased Block Chance"]
    assert item.explicit_mods == ["Immune to Chill", "No Physical Damage"]
    assert parse_item(raw.split("--------\nA shield")[0]).explicit_mods == item.explicit_mods
