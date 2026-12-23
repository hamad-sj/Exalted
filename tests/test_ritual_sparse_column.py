"""Sparse single-column Ritual Favours misread as a stash tab
(Pierre 2026-12-22, image-f3960985, the persistent "lots of
uniques missing" bug).

Scene (3440x1440): Favours window inset at 0.22-0.51w with ONE
populated column of uniques, inventory open. The stash probe
(region x<0.262w) saw 103 "slots" (Favours grid cells + world
scenery), classify said "stash", and the stash pass priced a
few column items at stash geometry, missed most, matched a
world false positive, and drew a fake "Stash: 3.2 ex" total
over a ground label. Verified on the screenshot in this VM:
the stash pass prices 5 slots, ALL in the inset column
(x 0.211-0.247w); the reward pass prices 8. The fix is
worker-level: a stash result priced in one inset column is a
reward window — smart scan retries the reward pass and keeps
it when it prices >=3, so the Stash total never draws.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W = 3440


def _slot(x, y, w=90, value=0.7):
    return {"rect": (x, y, w, 90), "unit_value": value}


def test_inset_column_favours_scene():
    slots = [_slot(847, 360, 141), _slot(850, 711, 141),
             _slot(848, 849, 70), _slot(847, 986, 70),
             _slot(726, 112, 74),
             _slot(224, 583, 70)]  # world false positive
    assert overlay.stash_result_inset_column(slots, W)


def test_inset_column_sparse_two():
    # Even 2 inset priced (nothing flush/middle) is a window,
    # not a tab — the >=3 count version missed shot f602dcec,
    # where exactly ONE item priced stash-side.
    slots = [_slot(847, 360), _slot(850, 711)]
    assert overlay.stash_result_inset_column(slots, W)


def test_inset_column_single_priced_shot6():
    # image-f602dcec: stash pass priced ONE large unique in the
    # Favours window; inventory priced ~30 and masked every
    # count-based retry; fake "Stash: 0.72 ex" total drew.
    slots = [_slot(880, 900, 141)]
    assert overlay.stash_result_inset_column(slots, W)


def test_inset_column_middle_band_blocks():
    # A priced rect in the panel's middle columns (0.10-0.19w)
    # means a real tab is open.
    slots = [_slot(847, 360), _slot(850, 711), _slot(500, 400)]
    assert not overlay.stash_result_inset_column(slots, W)


def test_inset_column_dense_right_side_blocks():
    # >8 priced, even all inset: too much for a sparse window.
    slots = [_slot(847 + (i % 3) * 160, 200 + (i // 3) * 150)
             for i in range(9)]
    assert not overlay.stash_result_inset_column(slots, W)


def test_inset_column_two_columns_favours():
    # image-f602dcec has TWO sparse Favours columns of large
    # uniques — both inset, nothing flush/middle: window.
    slots = [_slot(700, 300), _slot(705, 500), _slot(1200, 300),
             _slot(1205, 500), _slot(1210, 700)]
    assert overlay.stash_result_inset_column(slots, W)


def test_inset_column_not_real_stash():
    # Real tab: priced across all columns incl. flush-left.
    slots = [_slot(100 + (i % 6) * 240, 200 + (i // 6) * 150, 70)
             for i in range(12)]
    assert not overlay.stash_result_inset_column(slots, W)


def test_inset_column_flush_mass_blocks():
    # >=2 priced in the flush-left strip: a real panel is open.
    slots = [_slot(847, 360), _slot(850, 711), _slot(848, 849),
             _slot(120, 300), _slot(125, 500)]
    assert not overlay.stash_result_inset_column(slots, W)


def test_classify_real_stash_still_stash():
    # Dense flush-left grid + inventory: still a stash tab.
    slots = [(100 + (i % 6) * 72, 160 + (i // 6) * 74, 70, 68)
             for i in range(18)]
    assert overlay.classify_smart_scan(
        slots, True, W, img_height=1440) == "stash"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
