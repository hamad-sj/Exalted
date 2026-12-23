"""Cross-pass near-miss agreement promotion (Pierre 2026-12-22).

His Favours log (round-2 build): The Searing Touch (1,4)
0.621/0.122 and Sandstorm Visage (2,2) 0.567/0.083 were the
last two unlabeled items — near-misses in the reward pass.
No (score, margin) tier can take Sandstorm: the recorded
rare-boots->Nightfall false positive is 0.559/0.132 — score
only 0.008 lower, margin BETTER. unique_accepts therefore
stays as-is; the separator is agreement of two independent
passes (stash vs reward, or two reward geometries) on the
same name at the same rect, plus a 0.56 score floor the FP
fails on its own."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import stash_scan as ss


def _rec(name, score, margin, rect, fp=(2, 2)):
    return {"name": name, "footprint": fp, "score": score,
            "margin": margin, "rect": rect}


SEARING_A = _rec("The Searing Touch", 0.621, 0.122,
                 (944, 475, 72, 288), (1, 4))
SEARING_B = _rec("The Searing Touch", 0.598, 0.104,
                 (950, 470, 72, 288), (1, 4))
SANDSTORM_A = _rec("Sandstorm Visage", 0.567, 0.083,
                   (841, 731, 144, 144))
SANDSTORM_B = _rec("Sandstorm Visage", 0.552, 0.091,
                   (846, 736, 144, 144))
NIGHTFALL_FP_A = _rec("Nightfall", 0.559, 0.132,
                      (600, 400, 144, 288), (2, 4))
NIGHTFALL_FP_B = _rec("Nightfall", 0.551, 0.121,
                      (605, 405, 144, 288), (2, 4))


def test_searing_touch_promoted():
    out = ss.near_miss_agreement([SEARING_A], [SEARING_B])
    assert [r["name"] for r in out] == ["The Searing Touch"], out
    assert out[0]["score"] == 0.621, out  # best record wins


def test_sandstorm_promoted():
    out = ss.near_miss_agreement([SANDSTORM_A], [SANDSTORM_B])
    assert [r["name"] for r in out] == ["Sandstorm Visage"], out


def test_nightfall_fp_stays_rejected():
    # Even WITH agreement at the same rect, the FP's best
    # score 0.559 is under the 0.56 promotion floor.
    out = ss.near_miss_agreement([NIGHTFALL_FP_A],
                                 [NIGHTFALL_FP_B])
    assert out == [], out
    # And it still fails every unique_accepts tier.
    assert not ss.unique_accepts((2, 4), 0.559, 0.132)


def test_single_pass_no_promotion():
    assert ss.near_miss_agreement([SEARING_A], []) == []
    assert ss.near_miss_agreement([], [SEARING_B]) == []


def test_different_rect_no_promotion():
    far = _rec("The Searing Touch", 0.61, 0.11,
               (2000, 900, 72, 288), (1, 4))
    assert ss.near_miss_agreement([SEARING_A], [far]) == []


def test_weak_corroboration_no_promotion():
    weak = _rec("Sandstorm Visage", 0.49, 0.09,
                (846, 736, 144, 144))
    assert ss.near_miss_agreement([SANDSTORM_A], [weak]) == []
    thin_margin = _rec("Sandstorm Visage", 0.56, 0.05,
                       (846, 736, 144, 144))
    assert ss.near_miss_agreement([SANDSTORM_A],
                                  [thin_margin]) == []


def test_agreed_slots_navy_guard():
    from PIL import Image
    # Navy slot background (20,30,60) over the item's area,
    # bright scenery elsewhere.
    img = Image.new("RGB", (3440, 1440), (200, 180, 120))
    px = img.load()
    for yy in range(700, 900):
        for xx in range(800, 1000):
            px[xx, yy] = (20, 30, 60)
    slots = ss.agreed_near_miss_slots(
        [SANDSTORM_A], [SANDSTORM_B], img, lambda n: 0.25)
    assert len(slots) == 1, slots
    s = slots[0]
    assert s["name"] == "Sandstorm Visage" and s["unique"], s
    assert s["unit_value"] == 0.25 and s["total"] == 0.25, s
    # Same records over scenery (no navy) promote nothing.
    img2 = Image.new("RGB", (3440, 1440), (200, 180, 120))
    assert ss.agreed_near_miss_slots(
        [SANDSTORM_A], [SANDSTORM_B], img2, lambda n: 0.25) == []
    # Header band (y < 0.10h) promotes nothing even on navy.
    top_a = _rec("Sandstorm Visage", 0.567, 0.083,
                 (841, 60, 144, 144))
    top_b = _rec("Sandstorm Visage", 0.552, 0.091,
                 (846, 65, 144, 144))
    img3 = Image.new("RGB", (3440, 1440), (20, 30, 60))
    assert ss.agreed_near_miss_slots(
        [top_a], [top_b], img3, lambda n: 0.25) == []


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
