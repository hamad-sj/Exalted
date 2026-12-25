"""Headless regressions for v0.6.0, including UI commands with mocked Tk widgets."""
from pathlib import Path
import runpy
import re
from unittest.mock import Mock, patch

import craft_panel as ui
import craft_rules as rules
import craft_prices
import crafting
import general_craft
import gear_guide
from item_parser import parse_item
import market
import overlay

ROOT = Path(__file__).resolve().parents[1]
cases = runpy.run_path(str(ROOT / "tests" / "test_general_craft.py"))
GUIDE = gear_guide.load(ROOT / "guide-example.json")
PLATE = next(t for t in GUIDE.items if t.slot == "Body")


def armour(level=75, mods=None):
    base = cases["chest"](cases["FULL"] if mods is None else mods, "Rare", level)
    return parse_item(base.raw.replace("Armour: 851", "Armour: 1334\n--------\nRequirements:\nLevel: 73\nStr: 78"))


def test_centering_uses_measured_panel_size_and_keeps_dragging():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.root = Mock()
    for w,h,pw,ph in [(2560,1440,938,650), (1920,1080,623,470), (1366,768,1550,900)]:
        app.root.winfo_screenwidth.return_value = w
        app.root.winfo_screenheight.return_value = h
        app.root.winfo_reqwidth.return_value = pw
        app.root.winfo_reqheight.return_value = ph
        app._center_panel()
        app.root.geometry.assert_called_with(f"+{max(0,(w-pw)//2)}+{max(0,(h-ph)//2)}")
    app.root.winfo_reqwidth.return_value = 200
    app.root.winfo_reqheight.return_value = 100
    app._place_panel(123, 45)
    app.root.geometry.assert_called_with("+123+45")


def test_leveling_is_optional_and_does_not_change_the_build_or_trade():
    item = armour()
    assert (item.item_level,item.required_level) == (75,73)
    assert parse_item(item.raw.replace("Requirements:\nLevel: 73","Requires: Level 69, 50 Str")).required_level == 69
    assert cases["chest"]().required_level is None
    exact = crafting.plan(item, PLATE)
    assert exact.level == 80 and not exact.steps and not exact.repairs
    assert "+226 to maximum Life" in PLATE.mods and "+200 to maximum Life" in exact.leveling.mods
    assert PLATE.trade == exact.leveling.trade
    adapted = crafting.plan(item, exact.leveling)
    assert adapted.level <= 75 and adapted.repairs and "Thorns" in adapted.reason
    assert "Scarlet Hide" not in str(adapted) and "Gnawed Rib" not in str(adapted)
    assert not crafting.plan(armour(80), PLATE).leveling
    assert not crafting.plan(item, PLATE, fresh=True).leveling
    assert "+180 to maximum Life" in crafting.plan(armour(74), PLATE).leveling.mods


def test_level_boundary_and_preexisting_desecration():
    for level in (64,65,75,80):
        methods = general_craft.plan(armour(level)).repairs
        mats = {m for recipe in methods for m in recipe.materials}
        assert ("Gnawed Rib" in mats) == ("Scarlet Hide" in mats) == (level<=64)
        assert ("Incurable Hide" in mats) == (level>64)
        assert "Preserved Rib" in mats
    for mark in ("Scarlet Hide","Vermilion Gold","Crimson Iron"):
        assert not rules.mark_for(mark,None)
        assert rules.mark_for(mark,64)==mark and rules.mark_for(mark,65)!=mark
    item = armour(mods=cases["FULL"] + " (desecrated)")
    for plan in (general_craft.plan(item),crafting.plan(item,crafting.plan(item,PLATE).leveling)):
        assert plan.repairs and "desecrated" in plan.note
        assert not any(m.endswith(("Rib","Necromancy","Whittling")) for r in plan.repairs for m in r.materials)
    assert "Whittling" not in str(general_craft.plan(armour(mods=re.sub(r"{.*?}\n","",cases["FULL"]))))


def test_ambiguous_and_locked_items():
    for flag in ("Sanctified","Unrevealed Modifier","Corrupted","Fractured Item","Mirrored"):
        item = armour(80, cases["FULL"]+"\n--------\n"+flag)
        for plan in (general_craft.plan(item),crafting.plan(item,PLATE)):
            assert not (plan.repairs or plan.options or plan.steps)
    unknown = armour(mods=cases["FULL"].replace("76% increased Armour","Unknown modifier"))
    assert "Whittling" not in str(general_craft.plan(unknown))
    assert "Incurable Hide" not in str(general_craft.plan(armour(),league="Standard"))


def test_compare_prices_with_missing_data():
    plan = general_craft.plan(armour())
    quotes = craft_prices.Quotes({"Incurable Hide":500, "Omen of Sinistral Necromancy":3,
                                 "Preserved Rib":2, "Chaos Orb":1}, 200, "Cached")
    ordered = rules.ordered(plan.repairs,quotes)
    assert quotes.total(ordered[0].materials)==5 and quotes.total(ordered[1].materials)==500
    assert quotes.total(ordered[-1].materials) is None
    book = craft_prices.PriceBook("Test")
    with patch.object(book, "_get", return_value=None) as get:
        book.fetch(["Omen of Sinistral Necromancy"])
        assert {call.args[0] for call in get.call_args_list}=={"Ritual","Abyss"}


def test_level_dialog_repair_detail_icons_and_navigation():
    app = Mock(spec=overlay.Overlay)
    app.root = Mock()
    app.root.winfo_screenwidth.return_value = 2560
    app.viewport = Mock()
    app.control_font = ("Segoe UI", -23)
    app.cfg = {"hotkey_price_check":"ctrl+e"}
    app.character_level = 72
    font = Mock()
    font.metrics.return_value = 30
    app.body_fonts = [font]
    app._icon_column.side_effect = lambda label,names,pitch,manifest=None: setattr(label,"icon_column",names[0])
    book = craft_prices.PriceBook(market.DEFAULT_LEAGUE)
    view = ui.View(armour(),PLATE,False,book)
    with patch.object(ui.tk,"Frame"), patch.object(ui.tk,"Button") as buttons, \
         patch.object(ui.tk,"Label") as labels, patch.object(ui.View,"load"), \
         patch.object(ui,"_refresh") as refresh:
        def render(v):
            labels.reset_mock()
            buttons.reset_mock()
            app.guide_table = ui.table(app, "Oblivion Guardian", v)
            return [call.kwargs["text"] for call in labels.call_args_list]

        def click(part):
            next(call.kwargs["command"] for call in buttons.call_args_list if part in call.kwargs["text"])()

        assert any("Wait until level 73" in text for text in render(view))
        with patch("tkinter.simpledialog.askinteger",return_value=73):
            click("Character 72")
        assert app.character_level==73
        render(view)
        click("Adapt to iLvl 75")
        adapted = refresh.call_args.args[2]
        assert adapted.original is PLATE
        assert "Preserved Rib" in render(adapted)
        assert any(call.args[1]==["Preserved Rib"] for call in app._icon_column.call_args_list)
        click("Well of Souls")
        risk = render(adapted)
        assert any("76%" in text and "+65" in text for text in risk)
        assert any("Ctrl+E" in text for text in risk)
        click("Compare methods")
        assert adapted.selected is None
        render(adapted)
        click("Materials")
        assert "Preserved Rib" in render(adapted)
        click("Return to exact guide")
        assert refresh.call_args.args[2].target is PLATE

        # The same inexpensive addition changes verdict as the user's limit changes.
        general = ui.View(cases["chest"](cases["WARLORD"], "Rare", 81), None, False, book)
        assert any("Wait before spending" in text for text in render(general))
        general.quotes = craft_prices.Quotes({"Exalted Orb": 1}, 200, "Live")
        assert any("Worth improving" in text for text in render(general))
        with patch("tkinter.simpledialog.askfloat", return_value=.5):
            click("Limit 5 ex")
        assert app.craft_limit == .5
        assert any("Keep as-is" in text and "1 ex" in text for text in render(general))
        with patch("tkinter.simpledialog.askfloat", return_value=None):
            click("Limit 0.5 ex")
        assert app.craft_limit == .5
        repair = ui.View(armour(mods=cases["FULL"]+" (desecrated)"), None, False, book)
        repair.quotes = craft_prices.Quotes({"Incurable Hide": 97.082,
            "Omen of Sinistral Erasure": 1680, "Chaos Orb": 10.571}, 300, "Live")
        assert any("Keep as-is" in text and "97.082 ex" in text for text in render(repair))
        click("Random prefix")
        assert any("Keep as-is" in text and "1,690.571 ex" in text for text in render(repair))
