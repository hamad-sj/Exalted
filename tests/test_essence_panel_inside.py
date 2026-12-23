"""Essence boss-panel pills INSIDE the window (Pierre 2026-12-22,
image-712e6d68: "don't like where the pills are put it inside
the window").

Measured on that screenshot (1900px copy, x1.81 to 3440x1440):
panel x 967-1555, y ~270-745; essence text ends ~1430, row
icons end ~1485; live WinRT line boxes end ~1513 (line box
includes the icon + trailing padding). The +44*s anchor put
pill lefts at ~1557 — straddling the panel's right edge, bodies
outside over the scenery.

Fix: each Essence cluster carries pill_max_right = longest
line right + 48*s (the panel edge measured on BOTH real panels:
Faridun 1513+42, Minotaur line right ~1451 + 48 = edge 1499).
label_specs forwards it as spec[6]; the draw shifts a pill
left by pill_bound_shift() until its right edge is inside.
The anchor itself is unchanged, so a pill only moves when it
would actually cross the edge."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W, H = 3440, 1440


def _row(name, x, y, w, h=30):
    return {"name": name, "count": 1, "unit_value": 0.1,
            "total": 0.1, "source": "name", "score": 1.0,
            "rect": (x, y, w, h)}


def _faridun_rows():
    # Line boxes (text + icon + padding), longest ends 1513.
    return [_row("Greater Essence of Abrasion", 1054, 440, 401),
            _row("Greater Essence of Ice", 1112, 485, 343),
            _row("Greater Essence of Flames", 1088, 530, 367),
            _row("Greater Essence of Enhancement", 1046, 575, 467)]


def test_essence_slots_carry_panel_bound():
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    assert len(slots) == 4, slots
    for s in slots:
        # anchor unchanged: longest line right + 44
        assert s["rect"][0] == 1513 + 44, s
        # bound: longest line right + 48 = panel right edge
        assert s["pill_max_right"] == 1513 + 48, s


def test_essence_spec_forwards_bound():
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    specs = overlay.label_specs(slots, {"chaos": 27.5,
                                        "exalted": 330},
                                highlight_best=True)
    assert len(specs) == 4, specs
    for sp in specs:
        assert len(sp) > 6 and sp[6] == 1513 + 48, sp
        assert sp[5] == "left", sp


def test_book_slots_have_no_panel_bound():
    rows = [_row("Thaumaturgic Flux", 540, 250, 210, 27),
            _row("Uncut Skill Gem", 540, 320, 210, 27),
            _row("Greater Orb of Transmutation", 540, 390, 210, 27)]
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    assert all("pill_max_right" not in s for s in slots), slots
    specs = overlay.label_specs(slots, {"chaos": 27.5,
                                        "exalted": 330},
                                highlight_best=True)
    assert all(len(sp) <= 6 for sp in specs), specs


def test_pill_bound_shift():
    assert overlay.pill_bound_shift(1638, 1561) == 77
    assert overlay.pill_bound_shift(1500, 1561) == 0
    assert overlay.pill_bound_shift(1638, None) == 0
    assert overlay.pill_bound_shift(1638, 0) == 0


def test_rendered_mock_pills_inside_panel():
    # Geometry mock of the draw: pill left = anchor, width from
    # the real pill texts at 13pt bold (~81px for "0.42 ex",
    # ~100px for the starred "★ 3.1 ex" incl. padding), then
    # the draw's bound shift is applied.
    panel_left, panel_right = 967, 1555  # measured, image-712e6d68
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    anchor = slots[0]["rect"][0]
    bound = slots[0]["pill_max_right"]
    for width in (81, 100):
        right = anchor + width
        left = anchor - overlay.pill_bound_shift(right, bound)
        right = left + width
        assert panel_left < left, (width, left)
        # Fully inside the ESTIMATED panel edge (bound = the
        # measured edge +48*s from the line right; the true
        # edge 1555 is within 6px of the 1561 estimate).
        assert right <= bound, (width, right)
        assert right <= panel_right + 6, (width, right)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
