"""Per-attempt spending guidance, including the user's desecrated cuirass."""
from pathlib import Path
import runpy

import crafting
import craft_value as value
import general_craft
from craft_prices import Quotes

release = runpy.run_path(str(Path(__file__).with_name("test_improve_release.py")))
cases = release["cases"]
scores = runpy.run_path(str(Path(__file__).with_name("test_general_score.py")))


def chest():
    return release["armour"](mods=cases["FULL"] + " (desecrated)")


def test_screenshot_skip_and_selection_reprices():
    item = chest()
    plan = general_craft.plan(item)
    quotes = Quotes({"Incurable Hide":97.082, "Omen of Sinistral Erasure":1680, "Chaos Orb":10.571}, 400, "Live")
    choice = value.decide(item, plan, quotes)
    assert choice.kind == "skip" and "97.082 ex" in choice.why and "permanent" in choice.why
    random = next(m for m in plan.repairs if "Chaos Orb" in m.materials)
    other = value.decide(item, plan, quotes, selected=random)
    assert other.kind == "skip" and "1,690.571 ex" in other.why
    assert value.decide(item,plan,quotes,limit=2000).kind == "skip"


def test_open_suffix_and_t1_magic_can_be_worth_it():
    item = cases["chest"](cases["WARLORD"],"Rare",81)
    plan = general_craft.plan(item)
    quotes = Quotes({"Exalted Orb":1}, None, "Live")
    assert value.decide(item,plan,quotes).kind == "yes"
    assert value.decide(item,plan,quotes,limit=.5).kind == "skip"
    magic = scores["chest"](scores["PERFECT"])
    plan = general_craft.plan(magic)
    cheap = Quotes({"Orb of Augmentation":.12},None,"Live")
    assert value.decide(magic,plan,cheap).kind == "yes"
    assert value.decide(scores["chest"]("+47 to maximum Life"),plan,cheap).kind == "skip"


def test_caution_when_data_is_incomplete_or_price_is_old():
    item = cases["chest"]()
    plan = general_craft.plan(item)
    assert value.decide(item,plan,Quotes({},None,"Checking prices…")).kind == "wait"
    assert value.decide(item,plan,Quotes({},None,"No market data")).kind == "wait"
    prices = {"Greater Essence of the Body":2}
    assert value.decide(item,plan,Quotes(prices,200,"Cached",95)).kind == "wait"
    assert value.decide(item,plan,Quotes(prices,200,"Live",0)).kind == "yes"
    full = chest()
    partial = Quotes({"Incurable Hide":97},None,"Live")
    decision = value.decide(full,general_craft.plan(full),partial)
    assert decision.kind == "skip" and "quoted" in decision.why
    assert value.decide(full,general_craft.plan(full),Quotes({},None,"Live")).kind != "yes"


def test_build_verdict_uses_actual_goal_and_next_roll():
    item = scores["chest"](scores["PERFECT"])
    price = Quotes({"Orb of Augmentation":.12},None,"Live")
    plan = crafting.Plan(count=1, mods=[("Keep","Life")])
    plan.add("Test", "Test", "Orb of Augmentation")
    plan.add("Later", "Later", "Exalted Orb")
    assert value.decide(item,plan,price,for_build=True).kind=="yes"
    plan.mods=[("Extra","Life")]
    assert value.decide(item,plan,price,for_build=True).kind!="yes"
    assert value.decide(item,plan,price,for_build=False).kind=="yes"
    plan.steps[0]=crafting.Step("Remove","Test",("Orb of Augmentation",),True)
    assert value.decide(item,plan,price).kind!="yes"
    full=chest()
    exact=crafting.plan(full,release["PLATE"])
    assert value.decide(full,exact,price,for_build=True).kind=="adapt"
    assert value.decide(full,crafting.plan(full,exact.leveling),price,for_build=True).kind!="yes"


def test_nothing_to_do_and_low_cost_normal_base():
    item = cases["chest"]("", "Normal")
    quotes = Quotes({"Orb of Transmutation":.2},None,"Live")
    assert value.decide(item,general_craft.plan(item),quotes).kind=="test"
    assert value.decide(item,crafting.Plan(),quotes).kind=="skip"
    item.corrupted=True
    assert value.decide(item,general_craft.plan(item),quotes).kind=="skip"
