import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import gear_sales as gear
import overlay
from item_parser import parse_item

NOW = datetime(2026, 12, 23, 16, 0, tzinfo=timezone.utc)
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
MAGIC = """Item Class: Boots
Rarity: Magic
Healthy Iron Greaves of Speed
--------
Item Level: 80
--------
25% increased Movement Speed
+80 to maximum Life"""


def event(i=1, amount=10, text=RARE, unit="exalted"):
    data = gear.snapshot(parse_item(text))
    data["name"] = "Test Piece " + str(i)
    return dict(game="poe2", league="Test", event_id=str(i),
                detection_method="trade_history", item={"json": data},
                sold_at=(NOW - timedelta(hours=i)).isoformat(),
                price={"amount": amount, "currency": unit})


def matches(*events, text=RARE):
    return gear.comparable_sales(parse_item(text), "Test", [(events, False)], NOW)


def test_parser_keeps_properties_and_sockets_separate():
    i = parse_item(RARE)
    assert i.socket_mods == ["+12% to Fire Resistance"]
    assert i.implicit_mods == ["+10 to Strength"]
    assert i.gear_properties == {"Armour": "1200"}
    assert i.explicit_mods == ["+110 to maximum Life", "+36% to Lightning Resistance"]
    assert len(gear.snapshot(i)["sockets"]) == 2


def test_recent_sold_only_no_listings_or_repeat_ids():
    e = event()
    assert len(matches(e, e, dict(e, event_id="other"))) == 1
    for fields in (dict(status="listed"), dict(league="Hardcore"), dict(game="poe1"),
                   dict(detection_method="delisted"), dict(sold_at=None),
                   dict(sold_at="2026-12-23T15:01:00"), dict(price=None),
                   dict(event_id=""), dict(item={}), dict(item=None)):
        assert not matches(dict(e, **fields))
    assert not matches(event(-1), event(169), event(amount=float("nan")), event(unit="gold"))
    assert matches(event(168))
    assert not matches(event(), text=RARE + "\nUnidentified")


def test_match_rejects_different_build_or_socket_effects():
    for fields in (dict(rarity="Magic"), dict(baseType="Other Plate"), dict(ilvl=70),
                   dict(corrupted=True), dict(sockets=[{}]), dict(identified=False),
                   dict(runeMods=[]), dict(runeMods=["+12% to Cold Resistance"]),
                   dict(explicitMods=["+110 to maximum Mana"]), dict(properties=[]),
                   dict(implicitMods=[]), dict(mirrored=True)):
        e = event()
        e["item"]["json"].update(fields)
        assert not matches(e)
    assert matches(event(text=RARE.replace("110", "105")))
    assert not matches(event(text=RARE.replace("110", "40")))
    assert not matches(event(text=RARE.replace("1200", "800")))


def test_magic_item_bare_base_and_movement_speed():
    e = event(text=MAGIC)
    e["item"]["json"]["baseType"] = "Iron Greaves"
    assert matches(e, text=MAGIC)
    assert not matches(e, text=MAGIC.replace("25%", "10%"))
    assert not matches(e, text=MAGIC.replace("Iron", "Copper"))


def test_single_price_median_and_confidence():
    sales = matches(event(3, 999), event(2, 11), event(1, 10))
    assert [s.amount for s in sales] == [10, 11, 999]
    assert gear.estimate(sales, {}) == ("11 ex", "Low")
    assert gear.estimate(sales[:2], {})[0] == "Unavailable"
    sales = matches(*(event(i) for i in range(1, 11)))
    assert gear.estimate(sales, {}) == ("10 ex", "High")
    mixed = matches(event(1, 30), event(2, 5, unit="chaos"), event(3, 2, unit="divine"))
    assert gear.estimate(mixed, {})[0] == "Unavailable"
    assert gear.estimate(mixed, {"exalted": 300, "chaos": 25})[0] == "5.0 chaos"


def test_local_sale_requires_confirmation_data_and_distinct_time():
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        item = parse_item(RARE)
        clock = NOW.astimezone().strftime("%Y-%m-%d %H:%M")
        gear.record_sale(item, "Test", folder, "10 ex " + clock, NOW)
        path = folder / "recorded_sales.json"
        raw = path.read_text()
        assert "ignore this" not in raw and len(gear.read_events(path)) == 1
        for entry in ("10 ex " + clock, "0 ex " + clock, "nan div " + clock,
                      "30 ex 2020-01-01 12:00", "invalid"):
            try:
                gear.record_sale(item, "Test", folder, entry, NOW)
            except ValueError:
                pass
            else:
                raise AssertionError(entry)
        assert path.read_text() == raw
        assert "Manual" in gear.panel(item, "Test", {}, folder, NOW)[1]


def test_bad_export_does_not_crash_or_display_an_estimate():
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        (folder / "sales.json").write_text("bad")
        summary, detail = gear.panel(parse_item(RARE), "Test", {}, folder, NOW)
        assert "Unavailable" in summary and "Could not read" in detail


def test_gear_hover_expands_and_collapses_without_adding_loot():
    with tempfile.TemporaryDirectory() as d, patch.object(overlay, "APP_DIR", Path(d)):
        sales = [event(i, 20+i) for i in range(1, 4)]
        for i, e in enumerate(sales):
            e["sold_at"] = (datetime.now(timezone.utc) - timedelta(hours=i+1)).isoformat()
        (Path(d) / "sales.json").write_text(json.dumps({"events": sales}))
        app = overlay.Overlay.__new__(overlay.Overlay)
        app.cfg = {"league": "Test"}
        app.show, app.loot, app.ninja = Mock(), Mock(), Mock()
        app._finish_copy(RARE)
        compact = app.show.call_args
        assert compact.kwargs["compact"] and "22 ex" in compact.args[1]
        assert "Confidence" not in compact.args[1] and "Test Piece" not in compact.args[1]
        label, toggle = compact.kwargs["actions"][0]
        assert label == "Expand"
        toggle()
        expanded = app.show.call_args
        assert "Confidence" in expanded.args[1] and "Test Piece 2" in expanded.args[1]
        expanded.kwargs["actions"][0][1]()
        assert app.show.call_args.args == compact.args
        app.loot.add.assert_not_called()
