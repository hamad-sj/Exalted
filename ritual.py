"""Ritual-only pickup references and recognition on the 12 by 10 Favours board."""
import hashlib
import json
import math

import market
import stash_scan as scan

# Rounded, deliberately conservative Conquerors reference values in divines.
# Dec 25, 2026. See README for data sources. Never used in loot or trade pricing.
REFERENCES = {
    "Mageblood": 400, "Headhunter": 250, "Temporalis": 2000, "Voices": 400,
    "Runeseeker's Call": 300, "The Gnashing Sash": 200, "Rite of Passage": 150,
    "Kalandra's Touch": 50, "The Master's Reach": 40, "Pale Sovereign's Demand": 25,
    "The Fallen Formation": 25, "The Vertex": 9, "Pragmatism": 8,
    "The Wanderer": 7, "Safrin's Resolve": 6, "Bursting Decay": 6,
    "Twisted Empyrean": 6, "Eshtera's Path": 5,
}
MIN_DIV = 5


def _path(league):
    return market.CACHE / ("ritual-" + hashlib.sha256(league.encode()).hexdigest() + ".json")


def watchlist(prices, save=False):
    """Keep each league's first whole-divine reference, lowering on declines."""
    path = _path(prices.league)
    try:
        saved = json.loads(path.read_bytes())
        if not isinstance(saved, dict):
            saved = {}
    except (ValueError, OSError):
        saved = {}
    refs = REFERENCES.copy() if prices.league == market.DEFAULT_LEAGUE else {}
    for name, value in saved.items():
        if value == 0:
            refs.pop(name, None)
        elif isinstance(value, int) and MIN_DIV <= value < 1e8:
            refs[name] = value
    # Check the cheapest variant, including ordinary versions of special bases.
    cheapest = {}
    for cat, lines in prices.categories.items():
        if cat.startswith("Unique"):
            for name, value in lines:
                if math.isfinite(value):
                    cheapest[name] = min(value, cheapest.get(name, value))
    for name, value in cheapest.items():
        if MIN_DIV <= value < 1e8:
            refs[name] = min(int(value), refs.get(name, int(value)))
        else:
            refs.pop(name, None)
    if save:
        # Remember disqualified seed names if a later sync is partial.
        storage = dict(refs)
        if prices.league == market.DEFAULT_LEAGUE:
            storage.update({name: 0 for name in REFERENCES if name not in refs})
        market.atomic(path, json.dumps(storage, sort_keys=True).encode())
    return refs


def find_grid(img):
    """Locate the gold title, then fit both axes to repeated internal seams."""
    import numpy as np
    w, h = img.size
    if h < 480 or w < h:
        return None
    # The panel can move horizontally with aspect ratio and inventory.
    title = np.asarray(img.crop((0, round(.132*h), int(.74*w), round(.157*h))).convert("RGB"))
    r, g, b = title.astype(np.int16).transpose(2, 0, 1)
    gold = ((r > 150) & (g > 115) & (r > b + 38)).mean(axis=0)
    half = round(.088*h)
    integral = np.r_[0, gold.cumsum()]
    strength = (integral[2*half:] - integral[:-2*half]) / (2*half)
    if strength.max() < .42:
        return None
    peak = int(strength.argmax())
    plateau = np.flatnonzero(strength >= strength[peak] * .98)
    cx = round(float(np.mean(plateau[abs(plateau-peak) <= half//2]))) + half
    pitch = h * 70.3125 / 1440
    x0, y0 = cx - 6*pitch, .2475*h
    if x0 < 0 or x0 + 12*pitch > w:
        return None
    band = img.crop((0, round(.24*h), w, round(.75*h))).convert("L")
    # Clip art highlights so they cannot dominate the seam signal.
    a = np.minimum(np.asarray(band), 52).astype(np.float32)
    def fit(profile, count, origin, radius):
        shifts = np.arange(-radius, radius+1)
        lines = np.rint(origin + pitch*np.arange(1, count)).astype(int)
        idx = lines[:, None] + shifts
        offset = max(3, round(.10*pitch))
        contrast = profile[idx] - (profile[idx-offset]+profile[idx+offset])*.5
        peak = contrast.clip(-6, 30).mean(axis=0)
        i = int(peak.argmax())
        if peak[i] < 3 or (contrast[:, i] > 4).sum() < count//3:
            return None
        return origin + int(shifts[i])
    x = fit(a.mean(axis=0), 12, x0, round(.38*pitch))
    y = fit(a[:, round(x0):round(x0+12*pitch)].mean(axis=1), 10,
            y0-round(.24*h), round(.14*pitch))
    # A packed board hides most seams under artwork. Verify both gold
    # controls and the dark Tribute bar before accepting the title alone.
    def header_sample(mid):
        return np.asarray(img.crop((round(mid-.42*pitch), round(.184*h),
                                    round(mid+.42*pitch), round(.225*h))).convert("RGB"))
    def button(mid):
        r, g, b = header_sample(mid).astype(np.int16).transpose(2, 0, 1)
        return ((r > 125) & (g > 82) & (r > b+35)).mean() > .10
    if (button(cx-4.5*pitch) and button(cx+4.5*pitch)
            and (header_sample(cx).mean(axis=2) < 33).mean() > .5):
        if x is None or abs(x-x0) > .13*pitch:
            x = x0
        if y is None or abs(y+round(.24*h)-y0) > .07*pitch:
            y = y0-round(.24*h)
    if x is None or y is None:
        return None
    return (x, y+round(.24*h), pitch)


def _rect(grid, col, row, width=1, height=1):
    x, y, p = grid
    l, t = round(x+col*p), round(y+row*p)
    return l, t, round(x+(col+width)*p)-l, round(y+(row+height)*p)-t


def _crop(img, rect, inset=0, dx=0, dy=0):
    x, y, w, h = rect
    return img.crop((x+dx+inset, y+dy+inset, x+dx+w-inset, y+dy+h-inset))


def omen_match(img, rect, names, matrix, indexes):
    """Compare sparse art across small alignments. Reject close colour variants."""
    import numpy as np
    if not indexes:
        return None
    step = max(1, round(rect[2]*.033))
    crops = [_crop(img, rect, pad, dx, dy)
             for pad in (-step, 0, step)
             for dx in (-step, 0, step) for dy in (-step, 0, step)]
    scores = (scan._full_vectors(crops) @ matrix[indexes].T).max(axis=0)
    i = int(np.argmax(scores))
    best = names[indexes[i]]
    runner = max((score for score, j in zip(scores, indexes) if names[j] != best), default=0)
    if scores[i] >= .70 and scores[i]-runner >= .055:
        return best, float(scores[i])
    return None


def scan_board(img, grid, templates, prices):
    """Score the whole board once. Price cannot influence recognition."""
    import numpy as np
    names, matrix, coarse, meta = templates
    refs = watchlist(prices)
    cells = {}
    for y in range(10):
        for x in range(12):
            box = _crop(img, _rect(grid, x, y))
            if scan._cell_occupied(box) or scan._slot_bg_mask_array(np.asarray(box)).mean() > .12:
                cells[x, y] = box
    singles = [i for i, m in enumerate(meta) if (m["w"], m["h"]) == (1, 1)
               and not m["category"].startswith("Unique")]
    omens = [i for i in singles if names[i].startswith("Omen of ")]
    ordinary = [i for i in singles if i not in omens]
    candidates = []
    if ordinary:
        hits = scan.match_cells(list(cells.values()), names, matrix, coarse, allowed=ordinary)
    else:
        hits = [None]*len(cells)
    for ((x, y), cell), hit in zip(cells.items(), hits):
        rect = _rect(grid, x, y)
        if not scan._ghost_dim(cell, "Omen of "):
            omen = omen_match(img, rect, names, matrix, omens)
            if omen and (not hit or omen[1] > hit[1]):
                hit = omen
        if hit and not scan._ghost_dim(cell, hit[0]):
            candidates.append((hit[1], hit[0], rect, False))

    # Compare *all* names of the same size before consulting the watchlist.
    # Otherwise every ordinary belt would compete only with expensive belts.
    shapes = {(m["w"], m["h"]) for i, m in enumerate(meta)
              if names[i] in refs and m["category"].startswith("Unique")}
    for w, h in sorted(shapes):
        rects = [_rect(grid, x, y, w, h) for x, y in cells
                 if all((x+dx, y+dy) in cells for dx in range(w) for dy in range(h))]
        if not rects:
            continue
        crops = [_crop(img, r, pad) for r in rects for pad in (0, 2)]
        hits = scan._unique_best_batch(crops, names, meta, (w, h))
        for i, rect in enumerate(rects):
            hit = max(filter(None, hits[2*i:2*i+2]), key=lambda a: a[1], default=None)
            if not hit:
                continue
            name, score, second = hit
            if (name in refs and score >= .70 and score-second >= .10
                    and scan.unique_accepts((w, h), score, score-second, grid[2])
                    and not scan._ghost_dim(crops[2*i])):
                candidates.append((score, name, rect, True))

    slots = []
    for score, name, rect, unique in sorted(candidates, reverse=True):
        if any(scan._rect_overlap(rect, s["rect"]) > .3 for s in slots):
            continue
        value = refs.get(name) if unique else prices.lookup(name)
        if value is not None and (not math.isfinite(value) or value <= 0):
            value = None
        slots.append(dict(name=name, rect=rect, count=1, score=score, unique=unique, reference=unique,
                          unit_value=value, total=value or 0))
    stacks = [s for s in slots if scan._needs_count(s["name"], s["unique"])]
    for s, count in zip(stacks, scan.ocr_stack_counts([_crop(img, s["rect"]) for s in stacks])):
        s["count"] = count
        s["total"] = count * (s["unit_value"] or 0)
    return sorted(slots, key=lambda s: -s["total"])
