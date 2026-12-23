"""Smart-scan retry must not drop inventory labels (2026-12-22).

Pierre's live log: first (stash) pass drew "[labels] 22 label
specs from 22 slots (stash + inventory)", then the reward retry
won the inset Favours column and the final draw was "[labels]
5 ctrl+f label specs" — the retry REPLACED the whole pending
result, so every inventory pill vanished (screenshot confirms
an unpriced inventory grid). _flush_final now merges: the
retry's labels replace the stash/reward side, the first pass's
inventory-zone labels (anchor x >= 0.70w) and its Inventory
total pill survive unless the retry drew its own.

Run:  python -m pytest tests/test_retry_merge_inventory.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W = 3440
M = overlay.merge_retry_label_results


def _spec(x, y, text="1.0 ex"):
    return (x, y, text, "#ffffff")


def _total(x, text):
    return (x, 1000, text, None)


FIRST = (
    [_spec(900, 400, "0.74 ex"),            # bogus inset "stash"
     _spec(1000, 500, "1.0 ex"),
     _spec(3000, 900, "3.2 ex"),            # inventory items
     _spec(3100, 1000, "0.5 ex"),
     _spec(3200, 1100, "12 chaos")],
    [(850, 350, 70, 70), (3050, 950, 70, 70)],   # unrec: stash, inv
    [_total(400, "Stash: 3.2 ex"), _total(2900, "Inventory: 9.1 ex")],
    "Stash scan", "stash body")

RETRY = (
    [_spec(880, 420, "0.74 ex"),            # Favours rewards
     _spec(890, 560, "1.0 ex"),
     _spec(895, 700, "1.0 ex"),
     _spec(870, 900, "8.6 ex"),
     _spec(700, 300, "★ 3.9 chaos")],
    [],
    [],                                      # retry priced no totals
    "Screen scan", "reward body")


def test_inventory_labels_survive_retry():
    specs, unrec, totals, title, body = M(FIRST, RETRY, W)
    texts = [s[2] for s in specs]
    # All 5 reward pills kept, all 3 inventory pills carried over,
    # the 2 bogus inset stash pills gone.
    assert len(specs) == 8, texts
    assert "3.2 ex" in texts and "0.5 ex" in texts
    assert "12 chaos" in texts
    assert texts.count("0.74 ex") == 1      # retry's, not first's
    assert title == "Screen scan" and body == "reward body"


def test_inventory_total_carried_when_retry_has_none():
    _s, _u, totals, _t, _b = M(FIRST, RETRY, W)
    texts = [t[2] for t in totals]
    assert texts == ["Inventory: 9.1 ex"], texts


def test_inventory_unrec_rect_carried():
    _s, unrec, _t, _ti, _b = M(FIRST, RETRY, W)
    assert (3050, 950, 70, 70) in unrec
    assert (850, 350, 70, 70) not in unrec


def test_no_double_when_retry_priced_inventory_itself():
    retry = (RETRY[0] + [_spec(3002, 902, "3.2 ex")],
             [], [_total(2900, "Inventory: 9.4 ex")],
             "Screen scan", "reward body")
    specs, _u, totals, _t, _b = M(FIRST, retry, W)
    # Same-anchor inventory spec from the first pass is dropped
    # (retry drew its own); the other two still carry over.
    assert [s[2] for s in specs].count("3.2 ex") == 1
    assert len(specs) == 5 + 1 + 2
    assert [t[2] for t in totals] == ["Inventory: 9.4 ex"]


def test_stash_side_specs_never_carried():
    first = ([_spec(500, 400, "7.7 ex")], [], [], "Stash scan", "b")
    specs, _u, _t, _ti, _b = M(first, RETRY, W)
    assert "7.7 ex" not in [s[2] for s in specs]
    assert len(specs) == 5
