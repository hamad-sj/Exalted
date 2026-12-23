"""Runeshape video 471a19fa (2026-12-21): pills at/past book
right edge (~576/1920) from stretched OCR rects, twin pills
offset between rows from duplicate sightings ~40px apart."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
for _m in ('keyboard','tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, screen_scan

def _row(name, right, cy, count=3):
    return {"name": name, "count": count, "unit_value": 0.1,
            "total": 0.1 * count, "source": "name",
            "rect": (right - 220, cy - 13, 220, 27)}

def test_anchor_inside_book_despite_stretched_rect():
    # text rights ~531, one rect stretched to 563: old anchor
    # 563+21=584 (past book edge 576); median+cap -> <=557
    rows = [_row("Greater Regal Orb", 531, 200),
            _row("Greater Chaos Orb", 563, 281),
            _row("Greater Exalted Orb", 533, 362)]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    xs = {s["rect"][0] for s in slots}
    assert len(xs) == 1 and xs.pop() <= 1920 * 0.29, slots
    assert slots[0]["rect"][0] > 533  # clear of text

def test_essence_centered_anchor_uncapped():
    rows = [_row("Perfect Essence of Abrasion", 738, 200 + i * 60)
            for i in range(3)]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    assert slots[0]["rect"][0] == 738 + 33, slots  # max right + 44*s (past the row icon, 2026-12-22)
    # Inside-the-window bound (Pierre 2026-12-22): panel right
    # edge estimated at max right + 48*s; draw clamps to it.
    assert slots[0]["pill_max_right"] == 738 + 36, slots

def test_consensus_dedupes_offset_twin_rows():
    def sight(name, cy, count=3):
        return {"name": name, "count": count, "unit_value": 0.1,
                "total": 0.3, "rect": (311, cy - 13, 220, 27),
                "score": 1.0}
    # same row sighted at cy 200 (rune line) and 240 (text
    # line) by different variants; legit duplicate row at 362
    variants = [[sight("Greater Regal Orb", 200),
                 sight("Greater Regal Orb", 362)],
                [sight("Greater Regal Orb", 240)]]
    out = screen_scan.consensus_printed_matches(variants, 1920)
    cys = sorted(m["rect"][1] + m["rect"][3] / 2 for m in out)
    assert [round(c) for c in cys] == [240, 362], out  # twin gone, text-line kept



def test_essence_monster_left_panel_clear_of_text():
    # video b398537: centred names end ~575/1920, book cap
    # 0.29w=557 covered text ends; column must sit right of 575
    rows = [_row("Greater Essence of Sorcery", 575, 300),
            _row("Greater Essence of Command", 560, 330),
            _row("Perfect Essence of the Mind", 565, 360),
            _row("Greater Essence of Haste", 545, 390)]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    xs = {s["rect"][0] for s in slots}
    assert len(xs) == 1 and xs.pop() == 575 + 33, slots
    assert slots[0]["pill_max_right"] == 575 + 36, slots

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
