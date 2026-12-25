"""Regression cases for build-independent gear assessment."""
from unittest.mock import Mock

import gear_guide
import gear_score
import general_score as general
import overlay
from item_parser import parse_item


def chest(mods, rarity="Magic", level=82, flag=""):
    name = "Rapture Pelt\n" if rarity == "Rare" else ""
    return parse_item(f"Item Class: Body Armours\nRarity: {rarity}\n{name}Warlord Cuirass\n"
                      f"--------\nArmour: 1704\n--------\nItem Level: {level}\n--------\n"
                      f"+17% of Armour also applies to Elemental Damage (implicit)\n--------\n{mods}"
                      + ("\n--------\n" + flag if flag else ""))


PERFECT = "+250 to maximum Life"
GOOD = PERFECT + "\n+45% to Cold Resistance"
RAPTURE = """{ Prefix Modifier "A" (Tier: 2) }
+268 to Armour
{ Prefix Modifier "B" (Tier: 1) }
40% increased Armour
+47 to maximum Life
{ Suffix Modifier "C" (Tier: 3) }
+26 to Strength
{ Suffix Modifier "D" (Tier: 4) }
+30% to Cold Resistance
{ Suffix Modifier "E" (Tier: 2) }
47% reduced Poison Duration on you
{ Prefix Modifier "F" (Tier: 3) }
83% increased Armour"""


def test_magic_potential_is_independent_of_build_completion():
    item = chest(PERFECT)
    target = gear_guide.Target("Body", "body-armour", "Plate", False,
                               (PERFECT, "+35% to Fire Resistance", "+268 to Armour"), "")
    assert gear_score.compare(item, target).score == 33
    strong = general.assess(item)
    assert 80 <= strong.score < 100
    assert strong.rows[0].tier == 1 and strong.open_slots == 5
    assert strong.score > general.assess(chest("+225 to maximum Life")).score
    assert strong.score > general.assess(chest("+47 to maximum Life")).score + 30
    assert general.assess(chest(GOOD)).score > strong.score


def test_synergy_requires_separate_compatible_rolls():
    strong = general.assess(chest(GOOD))
    unrelated = general.assess(chest(PERFECT + '\n{ Suffix Modifier "X" (Tier: 1) }\n20% increased Cast Speed'))
    assert strong.synergies and strong.score > unrelated.score
    assert not unrelated.synergies
    result = general.assess(chest(RAPTURE, "Rare", 80))
    assert len(result.rows) == 6 and result.open_slots == 0
    assert result.rows[1].tier == 1 and "+47" in result.rows[1].text
    assert "40% increased Armour / +47 to maximum Life" in result.protect
    assert any("Armour" in name for name in result.synergies)
    assert not any("17%" in row.text for row in result.rows)
    assert not general.assess(chest('{ Prefix Modifier "B" (Tier: 1) }\n40% increased Armour\n+47 to maximum Life')).synergies


def test_restricted_gear_and_unknown_rolls_cannot_fake_a_perfect_base():
    for flag in ("Corrupted", "Mirrored"):
        result = general.assess(chest(PERFECT, flag=flag))
        assert result.open_slots == 0 and result.score < general.assess(chest(PERFECT)).score
    assert general.assess(chest(PERFECT, flag="Unidentified")) is None
    assert general.assess(chest(PERFECT, rarity="Unique")) is None
    assert general.assess(chest("A mysterious effect")).score is None
    assert general.assess(chest("", rarity="Normal")).score < general.assess(chest(PERFECT)).score
    assert general.assess(chest("", rarity="Normal", level=20)).score < general.assess(chest("", rarity="Normal")).score
    assert general.assess(chest('{ Prefix Modifier "X" (Tier: 1) }\n20% increased Light Radius')).score < 60
    assert general.assess(chest(PERFECT + "\nAn unknown effect")).score < general.assess(chest(PERFECT)).score


def test_same_general_score_on_both_hotkeys_and_without_matching_slot():
    target = gear_guide.Target("Body", "body-armour", "Plate", False, ("+50 to Strength",), "")
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.guide = gear_guide.Build("", "Test", "Endgame", (target,))
    app.show, app.loot, app.ninja = Mock(), Mock(), Mock()
    item = chest(PERFECT)
    expected = f"General {general.assess(item).score}/100"
    for guide in (True, False):
        app._finish_copy(item.raw, guide=guide)
        title = app.show.call_args.args[0]
        assert "Build 0/100" in title and expected in title
        dict(app.show.call_args.kwargs["actions"])["Score details"]()
        assert expected in app.show.call_args.args[0]
    app.guide = gear_guide.Build("", "Test", "Endgame", ())
    app._gear_check(item)
    assert expected in app.show.call_args.args[0] and "Build 0/100" not in app.show.call_args.args[0]
    app.guide = None
    app._gear_check(item)
    assert expected in app.show.call_args.args[0]
    app.loot.add.assert_not_called()
    app.ninja.prices.assert_not_called()


def test_other_builds_get_credit_for_useful_pairs_even_outside_bundled_tables():
    staff = parse_item("""Item Class: Quarterstaves
Rarity: Magic
Hefty Quarterstaff
--------
Item Level: 82
--------
{ Prefix Modifier "A" (Tier: 1) }
Adds 44 to 90 Physical Damage
{ Suffix Modifier "B" (Tier: 1) }
25% increased Attack Speed""")
    result = general.assess(staff)
    assert result.score >= 85 and "Physical attacks" in result.synergies
    assert not any(row.inferred for row in result.rows)
    assert not general.assess(chest("+32 to Strength")).protect
