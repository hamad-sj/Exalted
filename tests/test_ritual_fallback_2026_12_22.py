"""Ritual Favours + inventory open priced as fake stash (2026-12-22).

Bug report (3440x1440): Ctrl+F in Ritual
drew inventory pills + "Stash: <0.01 ex", no Favours pills. On his
screenshot the reward pass prices Crown of Thorns + Wondertrap and
the stash pass prices 0 stash-side items; the old sparse-retry gate
counted inventory matches, so a stash-mode result that priced only
the inventory was never retried as reward.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import overlay  # noqa: E402

W, H = 3444, 1441
# Stash-probe slots measured on the report screenshot: scenery
# left of the Favours panel, all inset (x_min ~0.165w).
MAREK_SLOTS = [(687, 276, 70, 68), (649, 279, 70, 68),
               (607, 363, 70, 68), (569, 366, 70, 68),
               (711, 369, 70, 68), (832, 420, 70, 68),
               (808, 690, 70, 68), (752, 922, 70, 68)]


def test_marek_screenshot_classifies_reward():
    assert overlay.classify_smart_scan(
        MAREK_SLOTS, True, W, inventory_slots=4,
        img_height=H) == "reward"


def test_stash_side_zero_priced_retries_reward():
    # Inset probe slots (reward window): keep reward with >=1.
    assert overlay.stash_retry_min_matches(MAREK_SLOTS, W, 0) == 1
    # No probe slots at all: same.
    assert overlay.stash_retry_min_matches([], W, 0) == 1
    # Flush-left grid really present (empty/rare stash tab):
    # one scenery false-match must not steal the draw.
    flush = [(20 + (i % 3) * 80, 200 + (i // 3) * 90, 70, 68)
             for i in range(9)]
    assert overlay.stash_retry_min_matches(flush, W, 0) == 2


def test_stash_side_priced_no_retry():
    assert overlay.stash_retry_min_matches(MAREK_SLOTS, W, 1) is None
    assert overlay.stash_retry_min_matches(MAREK_SLOTS, W, 12) is None


if __name__ == "__main__":
    test_marek_screenshot_classifies_reward()
    test_stash_side_zero_priced_retries_reward()
    test_stash_side_priced_no_retry()
    print("PASS")
