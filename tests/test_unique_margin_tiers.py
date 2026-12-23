"""Score-tiered unique margin acceptance (Pierre 2026-12-22).

Pierre's live Favours log: the reward retry priced only 5 items
while TRUE uniques were rejected as near-misses on MARGIN
despite high absolute scores — large gear art is shared across
similar-shaped uniques, so the runner-up is a lookalike and the
flat multi-cell margin (0.14) rejects genuine items:

  Bristleboar (2,3) 0.816/0.092, Visage of Ayah (2,2)
  0.791/0.139, Death's Hand (2,3) 0.684/0.085, Screamcatcher
  (1,4) 0.656/0.124, Belmund's Bane (1,3) 0.660/0.110,
  Adonia's Ego (1,3) 0.585/0.162, Nightfall (2,4) 0.586/0.188.

unique_accepts adds score-tiered margin relief for multi-cell
footprints only. Every recorded false positive must stay
rejected: rare merchant boots as Nightfall 0.559/0.132, the
shield-half flask 0.57/0.17, the synthetic flask shape
0.52/0.22 (test_stash_scan bar test), essence/ring cells vs
1x1 uniques (<=0.59, margin <0.08). The inventory flask
Opportunity near-miss (0.513/0.192) sits inside the flask
false-positive envelope, so flasks get NO tier and it stays
rejected by design.

Run:  python -m pytest tests/test_unique_margin_tiers.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import stash_scan as ss

A = ss.unique_accepts


# --- true Favours uniques from Pierre's 2026-12-22 log -------
def test_bristleboar_high_score_low_margin():
    assert A((2, 3), 0.816, 0.092)


def test_visage_margin_just_under_flat_bar():
    # 0.139 vs the flat 0.14 margin: rejected by 0.001 before.
    assert A((2, 2), 0.791, 0.139)


def test_deaths_hand():
    assert A((2, 3), 0.684, 0.085)


def test_screamcatcher():
    assert A((1, 4), 0.656, 0.124)


def test_belmunds_bane_better_twin():
    assert A((1, 3), 0.660, 0.110)


def test_adonias_ego_high_margin_near_bar():
    assert A((1, 3), 0.585, 0.162)


def test_nightfall_high_margin_near_bar():
    assert A((2, 4), 0.586, 0.188)


def test_base_bar_still_accepts():
    assert A((2, 2), 0.61, 0.15)       # Grip of Winter shape
    assert A((1, 1), 0.60, 0.20)       # 1x1 base bar
    assert A((1, 2), 0.594, 0.39)     # Blood of the Warrior


def test_small_cell_relaxed_base_bar():
    # 1080p Favours near-misses 0.589-0.611 (2026-12-21) via the
    # _unique_bar small-cell relaxation, unchanged by the tiers.
    assert A((2, 3), 0.589, 0.13, cell_px=54)


# --- recorded false positives stay rejected -------------------
def test_rare_boots_as_nightfall_rejected():
    assert not A((2, 4), 0.559, 0.132)


def test_shield_half_flask_rejected():
    assert not A((1, 2), 0.57, 0.17)


def test_synthetic_flask_shape_rejected():
    # test_stash_scan bar test: flask 0.52 / margin 0.22 is a
    # designed rejection (only runaway margins pass for flasks).
    assert not A((1, 2), 0.52, 0.22)


def test_inventory_opportunity_flask_stays_rejected():
    # 0.513/0.192 is inside the flask false-positive envelope
    # above; no tier may accept it (documented in unique_accepts).
    assert not A((1, 2), 0.513, 0.192)


def test_essence_ring_cells_vs_1x1_rejected():
    assert not A((1, 1), 0.59, 0.07)
    assert not A((1, 1), 0.73, 0.05)   # tiers never apply to 1x1


def test_between_tiers_rejected():
    assert not A((2, 3), 0.65, 0.09)    # under the 0.64-tier floor
    assert not A((1, 3), 0.637, 0.126)  # Belmund's weaker twin
    assert not A((2, 1), 0.574, 0.127)  # Midnight Braid: still out
    assert not A((2, 2), 0.70, 0.07)   # high score, no margin
