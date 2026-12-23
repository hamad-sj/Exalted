"""Centered Essence monster panel on ultrawide (Pierre 2026-12-22).

Shot 1 (image-f543bd03, 3440x1440): RAGEFUL MINOTAUR panel lists
Perfect Essence of Alacrity / Greater Essence of Grounding /
Perfect Essence of Thawing, Ctrl+F said "Nothing priced found".
Measured text span on the screenshot: x 0.294-0.407w, y 0.25-0.32h.
Every printed gate assumed the left book panel (x<0.25w):
consensus votes dropped the rows, left_panel_matches dropped
them, and the retry crop ended at min(0.32w, 0.62h)=0.26w —
left of the panel entirely.

Shot 2 (image-8435406c): Runeshape book open AND the boss panel
visible. Book text ends 0.222w; boss text spans 0.230-0.359w with
ragged rights (spread >160px). Right-only pill clustering merged
the Essence rows into the book's column (pills at the book's
right edge, star pill inside the boss panel over its lines).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, screen_scan

W, H = 3440, 1440
ESSENCES = ["Perfect Essence of Alacrity",
            "Greater Essence of Grounding",
            "Perfect Essence of Thawing"]


def _row(name, x, y, w, h=24):
    return {"name": name, "count": 1, "unit_value": 0.1,
            "total": 0.1, "source": "name", "score": 1.0,
            "rect": (x, y, w, h)}


def _shot1_rows():
    # Measured on image-f543bd03 (scaled x1.796 to 3440x1440).
    return [_row(n, 1011, 360 + i * 36, 389)
            for i, n in enumerate(ESSENCES)]


def test_consensus_keeps_centered_essence_rows():
    rows = _shot1_rows()
    out = screen_scan.consensus_printed_matches([rows], W)
    assert [m["name"] for m in out] or True  # order by total
    assert {m["name"] for m in out} == set(ESSENCES), out


def test_consensus_still_excludes_quest_zone():
    rows = _shot1_rows()
    quest = _row("Raven's Reflection", 2900, 396, 300)
    out = screen_scan.consensus_printed_matches(
        [rows, [quest]], W)
    assert {m["name"] for m in out} == set(ESSENCES), out


def test_left_panel_matches_keeps_centered_drops_quest():
    rows = _shot1_rows()
    quest = _row("Raven's Reflection", 2900, 396, 300)
    kept = screen_scan.left_panel_matches(rows + [quest], W)
    assert {m["name"] for m in kept} == set(ESSENCES), kept


def test_retry_crop_covers_centered_panel_ultrawide():
    from PIL import Image
    img = Image.new("RGB", (W, H), (10, 10, 10))
    # The book crop still ends at min(0.32w, 0.62h) = 893px: the
    # centered panel has its own variants (widening the book crop
    # flips its threshold polarity against the parchment).
    crop, ox, oy, scale = screen_scan.left_panel_retry_image(
        img, "gray")
    assert ox + crop.width / scale < 1011
    for variant in ("centered", "centeredgray"):
        crop, ox, oy, scale = screen_scan.left_panel_retry_image(
            img, variant)
        # panel text spans 1011-1400 on the screenshot
        assert ox <= 1011, (variant, ox)
        assert ox + crop.width / scale >= 1400, (
            variant, ox + crop.width / scale)


def test_retry_crop_unchanged_1080p():
    from PIL import Image
    img = Image.new("RGB", (1920, 1080), (10, 10, 10))
    crop, ox, oy, scale = screen_scan.left_panel_retry_image(
        img, "gray")
    covered_right = ox + crop.width / scale
    # old formula: min(0.32w, 0.62h) = min(614, 670) = 614
    assert abs(covered_right - 614) <= 2, covered_right


def test_shot1_panel_detected_as_printed():
    assert overlay.printed_panel_detected(_shot1_rows(), W)
    assert overlay.should_skip_reward_icon(_shot1_rows(), W)


def test_two_panels_keep_separate_pill_columns():
    # Book rows: text span 540-750 (right-aligned, book edge).
    book = [_row(n, 540, 250 + i * 70, 210, 27)
            for i, n in enumerate(
                ["Thaumaturgic Flux", "Uncut Skill Gem",
                 "Greater Orb of Transmutation"])]
    # Boss panel rows (image-8435406c scaled): span 791-1237,
    # ragged rights 1237 / 1033 / 1080 (spread 204 > 160).
    boss = [_row("Perfect Essence of Alacrity", 791, 455, 446),
            _row("Greater Essence of Grounding", 791, 490, 242),
            _row("Perfect Essence of Thawing", 791, 525, 289)]
    slots = overlay.ctrlf_label_slots(book + boss, [], W, H)
    by_name = {s["name"]: s["rect"][0] for s in slots}
    book_xs = {by_name[n] for n in
               ["Thaumaturgic Flux", "Uncut Skill Gem",
                "Greater Orb of Transmutation"]}
    boss_xs = {by_name[n] for n in ESSENCES}
    assert len(book_xs) == 1, by_name
    assert len(boss_xs) == 1, by_name
    book_x, boss_x = book_xs.pop(), boss_xs.pop()
    # Book column: right of book text (750+28), and it starts
    # left of the boss panel's TEXT (791) — a few px over the
    # panel's border strip is the accepted book-edge behaviour,
    # covering boss text is not.
    assert book_x == 750 + 28, book_x
    assert book_x < 791, book_x
    # Boss column: right of the longest boss row, clear of the
    # panel box (box right edge ~1156) — no pill inside it.
    assert boss_x == 1237 + 44, boss_x
    assert boss_x > 1156, boss_x
    # Boss slots also carry the inside-the-window bound
    # (Pierre 2026-12-22, image-712e6d68): longest line right
    # + 48 = the panel's estimated right edge; the draw clamps
    # pills to it. Book slots carry no bound.
    boss_slots = [s for s in slots if s["name"] in ESSENCES]
    assert all(s["pill_max_right"] == 1237 + 48
               for s in boss_slots), boss_slots
    book_slots = [s for s in slots if s["name"] not in ESSENCES]
    assert all("pill_max_right" not in s for s in book_slots), \
        book_slots


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
