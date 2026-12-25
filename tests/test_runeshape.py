"""Offline category recognition and market ranking checks."""
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw

import market
import overlay
from price_sources import NinjaClient, NinjaPrices, TradeUnavailable
import runeshape as rune


def book(names):
    image = Image.new("RGB", (2048, 1152), "#261f14")
    draw = ImageDraw.Draw(image)
    for i, name in enumerate(names):
        y = round(183 + 50.45*i)
        draw.rectangle((54, y-20, 579, y+20), "#c9bda2")
        if name is None:
            continue
        # Synthesize noisy column sums, no original screenshots needed.
        width, signature = rune._PROFILES[name]
        x = 577-width
        draw.line((x, y-6, x, y+5), fill="#111111")
        draw.line((571, y-6, 571, y+5), fill="#111111")
        start = 577-96-(56 if name.endswith("Mace") else 0)
        for j, char in enumerate(signature):
            n = int(char, 16)
            if n:
                draw.rectangle((start+j*2, y-7, start+j*2+1, y-8+n), "#30251a")
    return image


def test_categories_in_any_order_at_multiple_sizes():
    for group in [("Boots", "Body Armour", "Helmet", "Gloves"),
                  ("One Hand Mace", "Spear", "Talisman", "Sword", "Two Hand Mace", "Quarterstaff")]:
        panel = book(group)
        for size in ((2048, 1152), (2560, 1440), (1920, 1080)):
            rows = rune.detect(panel.resize(size))
            assert tuple(k for _, k in rows) == group, (size, rows)


def test_ocr_and_mixed_currency_list_fallback():
    panel = book([None, None])
    ocr = Mock(return_value=[("Unique Ring", 10, 50, 400, 36), ("Unique Belt", 10, 200, 400, 36)])
    assert rune.detect(panel, ocr) == [(183, "Ring"), (233, "Belt")]
    ocr.return_value[1] = ("Divine Orb", 10, 200, 400, 36)
    assert not rune.detect(panel, ocr)
    assert not rune.detect(book(["Helmet"]))
    assert not rune.detect(Image.fromarray(np.full((720, 1280), 175, dtype=np.uint8)))


def test_scan_compares_names_not_variants_or_special_drops():
    prices = NinjaPrices("Example", unique_quotes=[
        ("A", "Iron Helm", 50), ("a", "Iron Helm", 1),
        ("B", "Tribal Mask", 1), ("C", "Steel Greaves", 5),
        ("D", "Runemastered Leather Boots", 500), ("Unknown", "", 50),
        ("Temporalis", "Silk Robe", 5000), ("Bad", "Cap", float("nan"))])
    rows = [(183, "Helmet"), (233, "Boots"), (284, "Body Armour")]
    specs, totals, _ = rune.recommend(rows, prices, 1152)
    assert specs[0][2].startswith("2 at 1+ div") and "Top" in specs[0][2]
    assert specs[1][2].startswith("★ 1 at 5+ div")
    assert specs[2][2] == "No data" and "Partial" in totals[1][2]
    assert "Pick Boots" in totals[0][2]
    assert all(x > 540 for x, *_ in specs)


def test_median_full_tie_and_missing_price_states():
    rows = [(183, "One Hand Mace"), (233, "Two Hand Mace")]
    quotes = [("A", "Slim Mace", .1), ("B", "Giant Maul", .2)]
    prices = NinjaPrices("Test", unique_quotes=quotes)
    specs, totals, _ = rune.recommend(rows, prices, 1152)
    assert "★ Median" in specs[1][2] and "Two Hand Mace" in totals[0][2]
    quotes.append(("C", "Morning Star", .3))
    for expected in ["Tied", "Only one", "No unique"]:
        specs, totals, _ = rune.recommend(rows, prices, 1152)
        assert expected in totals[0][2] and all("★" not in s[2] for s in specs)
        quotes[:] = quotes[:1] if len(quotes) > 1 else []


def test_ctrl_f_routes_to_local_market_before_icon_scan():
    lines = [{"baseType": "Arced Blade", "name": "A", "primaryValue": 2},
             {"baseType": "War Spear", "name": "B", "primaryValue": .5},
             {"baseType": "War Spear", "name": "C", "primaryValue": 6, "corrupted": True},
             {"baseType": "War Spear", "name": "D", "primaryValue": 6, "listingCount": 0}]
    def cached(url):
        return {"lines": lines if url.endswith("=UniqueWeapons") else []}, 123
    app = object.__new__(overlay.Overlay)
    app.ninja = NinjaClient("Test")
    app.cfg = {}
    app._show_scan_results = Mock()
    app.show = Mock()
    with patch.object(market, "cached", cached), patch.object(
            overlay, "capture_screen", return_value=book(["Sword", "Spear"])), patch.object(
            overlay.ritual, "find_grid") as ritual:
        app._smart_worker()
        ritual.assert_not_called()
        app.show.assert_not_called()
        specs, _, totals, *_ = app._show_scan_results.call_args.args
        assert specs[0][2].startswith("★") and "Pick Sword" in totals[0][2]
        assert app.ninja.prices().lookup("C") == 6
        assert not app._scanning and not app._stash_scanning
        app.ninja = Mock()
        app.ninja.prices.side_effect = TradeUnavailable("No cache")
        app._smart_worker()
        assert "Sync.cmd" in app.show.call_args.args[1]


def test_repeat_scan_keeps_book_clear_when_switching_to_longer_list():
    armour = ("Helmet", "Gloves", "Boots", "Body Armour")
    weapons = ("Sword", "Two Hand Mace", "Talisman", "Spear", "Quarterstaff", "One Hand Mace")
    prices = NinjaPrices("Test", unique_quotes=[("A", "Iron Helm", 5), ("B", "Gold Gloves", .3),
                                               ("C", "War Spear", .4), ("D", "Giant Maul", 1)])
    for height in (720, 1080, 1152, 1440, 2160):
        scale = height / 1152
        size = (round(2048*scale), height)
        frames = [book(group).resize(size) for group in (armour, weapons)]
        old = []
        for image, group in zip(frames * 2, (armour, weapons) * 2):
            rows = rune.detect(overlay.mask_pill_rects(image, old))
            assert [k for _, k in rows] == list(group)
            specs, totals, _ = rune.recommend(rows, prices, height)
            old = []
            for x, y, _, _, _, anchor in specs:
                pad = max(2, round(4*max(.6, height/1440)))
                assert anchor == "left" and x-pad-2 >= round(590*scale)
                old.append((x-pad, y-round(24*scale), x+round(225*scale), y))
            for x, y, _, (_, h) in totals:
                assert y-h/2-2 > round(457*scale)
                old.append((x-round(200*scale), y-h/2, x+round(200*scale), y+h/2))
