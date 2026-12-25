"""Local recognition and price comparisons for Runeshape unique choices."""
import math
import re
from statistics import median

from price_sources import price_age_text, format_price

# Last word of an English unique base, from the PoE2DB class lists.
# Keep the two mace groups separate and combine both sword groups.
_BASES = {
    "Helmet": "hood helm helmet cap crown greathelm mask circlet tiara visage visor",
    "Gloves": "mitts bracers gloves gauntlets cuffs wraps manchettes bands",
    "Boots": "greaves boots sandals slippers sabatons leggings shoes cuisses",
    "Body Armour": ("vest robe coat vestments garb jacket garment armour raiment cuirass "
                    "plate mail mantle platemail regalia markings ringmail"),
    "Dagger": "dagger shank knife",
    "Sword": "sword shortsword longsword blade",
    "Two Hand Mace": "greatclub greathammer greatmace maul sledge",
    "One Hand Mace": "club mace warpick hammer star forgehammer",
    "Talisman": "talisman",
    "Spear": "spear",
    "Quarterstaff": "quarterstaff",
    "Belt": "belt",
    "Amulet": "amulet chain pendant",
    "Ring": "ring signet",
    "Bow": "bow shortbow greatbow",
    "Crossbow": "crossbow cannon instrument",
    "Quiver": "quiver",
    "Staff": "staff oar",
    "Sceptre": "sceptre",
    "Wand": "wand fork",
    "Shield": "shield buckler targe defender fortress",
    "Focus": "focus",
}
_BY_SUFFIX = {word: kind for kind, words in _BASES.items() for word in words.split()}

# Scout supplies the item class instead of the base. Resolve the whole
# class before checking suffixes, especially for Two Hand Maces.
_CLASSES = {k.lower(): k for k in _BASES}
_CLASSES.update({k.lower()+"s": k for k in _BASES})
_CLASSES.update({"staves": "Staff", "quarterstaves": "Quarterstaff", "foci": "Focus",
                 "focuses": "Focus", "one hand swords": "Sword", "two hand swords": "Sword",
                 "one hand sword": "Sword", "two hand sword": "Sword", "body armours": "Body Armour"})


def category(base):
    text = " ".join(base.lower().replace("-", " ").replace("_", " ").replace("handed", "hand").split())
    return _CLASSES.get(text) or _BY_SUFFIX.get(text.split(" ")[-1])


# Conservative exclusions for reported exclusive sources. This is not an
# Expedition drop table. Keep these independent of Ritual pickup references.
_RESTRICTED = {s.casefold() for s in (
    "Eshtera's Path", "Safrin's Resolve", "Sandstorm Visage", "Temporalis",
    "Zaida's Longevity", "Beyond Reach", "Choir of the Storm", "Hand of Wisdom and Action",
    "Skin of the Loyal", "The Pandemonius", "Xoph's Blood", "Ab Aeterno", "Morior Invictus",
    "Sacred Flame", "Sine Aequo", "Solus Ipse", "Atziri's Contempt", "Atziri's Rule",
    "Atziri's Splendour", "Atziri's Step", "Drillneck", "Flesh Crucible", "Assailum",
    "Collapsing Horizon", "Perfidy", "Strugglescream", "Horror's Flight", "Sadist's Mercy",
    "The Auspex", "The Raven's Flock", "Veilpiercer", "Keeper of the Arc", "Olrovasara",
    "Svalinn", "Decree of Acuity", "Decree of Flight", "Decree of Loyalty", "Opportunity",
    "The Ordained", "Forgotten Warden", "Liminal Coil", "Periphery", "Sylvan's Effigy",
    "Vestige of Darkness", "Beetlebite", "Ingenuity", "Pragmatism", "The Burden of Shadows",
    "Glimpse of Chaos", "Hateforge", "Mahuxotl's Machination", "Zerphi's Genesis",
    "Darkness Enthroned", "Grip of Kulemak", "The Unborn Lich", "Undying Hate",
    "Bursting Decay", "Death Articulated", "The Gnashing Sash", "Eyes of the Runefather",
    "The Unleashed", "Twisted Empyrean", "Eventide Petals", "Uhtred's Chalice",
    "Heart of the Well", "Rite of Passage", "Nightfall", "The Master's Reach",
    "The Fallen Formation",
)}

# Width and 1-D ink profiles of 96 pixels of ten English labels
# in 1152-height coordinates. No rune sequence or row order is assumed.
_PROFILES = {
    "Helmet": (139, "8417318443000096114b0363514905415515517343083100"),
    "Gloves": (132, "290291390363510003942550b32623702633136351356200"),
    "Boots": (124, "1462570761860744400007c3822723715525508520556000"),
    "Body Armour": (193, "2e0164320001446830831072163183272270361490381100"),
    "Sword": (131, "27408419317352000066721542553306326308112624e000"),
    "Two Hand Mace": (223, "1aa11264466331833720000c411880443602812804627900"),
    "Talisman": (156, "6100012f410536705a064155503814814805367047148000"),
    "Spear": (123, "805527408317318343000065630922715534053670381100"),
    "Quarterstaff": (184, "24705458029122b3047461471145621b51264a20a5277200"),
    "One Hand Mace": (218, "007744790752650755500007b114e1273a20931631733e10"),
}


# Shared layout in 1152-high client coordinates. Keep drawn labels and
# their rescan masks outside the book crop, including the rightmost glyph.
_BOOK_RIGHT = 590
_LABEL_X = _BOOK_RIGHT + 14
_SIXTH_ROW_Y = 435


def _match(pixels):
    import numpy as np
    # Reject stray dark pixels. Measure the ink relative to the parchment.
    contrast = np.maximum(0., np.median(pixels) - 30 - pixels.astype(float))
    cols = contrast.sum(axis=0) / 100
    ink = np.flatnonzero(cols[:-5] > 1.25)
    if not len(ink) or not 321 <= ink[-1] <= 331:
        return None
    measured = len(cols) - 5 - ink[0]
    scores = []
    for name, (width, profile) in _PROFILES.items():
        if abs(width - measured) > 7:
            continue
        ref = np.array([int(c, 16) for c in profile], dtype=float)
        ref -= ref.mean()
        ref /= np.linalg.norm(ref)
        best = -1
        # Include One or Two in the sample, as Hand Mace is shared.
        end = len(cols) - 5 - (56 if name.endswith("Mace") else 0)
        for shift in range(-4, 5):
            sample = cols[end + shift - 96:end + shift].reshape(48, 2).mean(axis=1)
            sample -= sample.mean()
            best = max(best, float(sample @ ref) / max(.01, np.linalg.norm(sample)))
        scores.append((best, name))
    scores.sort(reverse=True)
    if scores and scores[0][0] >= .64 and (len(scores) == 1 or scores[0][0] - scores[1][0] > .09):
        return scores[0][1]
    return None


def detect(img, ocr=None):
    """Only claim a multi-row book of unique classes. Leave currency to normal OCR."""
    if img.height < 540 or img.width < img.height:
        return []
    import numpy as np
    from PIL import Image
    scale = img.height / 1152
    # The book is anchored to the left edge and scales with client height.
    crop = img.crop((0, 0, round(_BOOK_RIGHT*scale), round(760*scale))).convert("L")
    book = crop.resize((_BOOK_RIGHT, 760), Image.Resampling.BILINEAR)
    a = np.asarray(book)
    rows = []
    for i in range(11):
        y = round(183 + 50.45*i)
        # Light text band, dark horizontal divider immediately above.
        if (np.mean(a[y-12:y+12, 284:575] > 140) < .70
                or np.mean(a[y-28:y-23, 284:575] < 135) < .65):
            break
        rows.append((y, _match(a[y-8:y+8, 245:582])))
    if len(rows) < 2:
        return []
    if ocr and any(not name for _, name in rows):
        # Run one OCR pass just on the printed column, never on the map.
        region = book.crop((284, 160, 580, rows[-1][0]+21))
        try:
            lines = ocr(region.resize((region.width*3, region.height*3)), lossless=True)
        except Exception:
            lines = []
        labels = {"unique"+re.sub(" ", "", k.lower()): k for k in _BASES}
        for text, _, top, _, h in lines:
            name = labels.get(re.sub("[^a-z]", "", text.lower()))
            cy = 160 + (top+h/2)/3
            for i, (y, found) in enumerate(rows):
                if name and not found and abs(cy-y) < 18:
                    rows[i] = (y, name)
    if any(not name for _, name in rows):
        return []
    return [(round(y*scale), name) for y, name in rows]


def _groups(quotes):
    """Count distinct names, never variants. Counts are not weighted drop odds."""
    groups = {}
    for name, base, value in quotes:
        key = name.strip().replace("’", "'").casefold()
        words = base.lower().split()
        kind = category(base)
        if "runemastered" in words or "runeforged" in words:
            continue
        if not kind or not key or key in _RESTRICTED or not math.isfinite(value) or value <= 0:
            continue
        group = groups.setdefault(kind, {})
        if key not in group or value < group[key][1]:
            group[key] = (name, value)
    return groups


def _score(entries):
    values = [v for name, v in entries.values()]
    return (sum(v >= 5 for v in values), sum(v >= 1 for v in values), median(values))


def recommend(rows, prices, height):
    scale = height/1152
    groups = _groups(prices.unique_quotes)
    scores = {k: _score(group) for k, group in groups.items()}
    used_scout = any(key in prices.scout_prices for _, k in rows for key in groups.get(k, {}))
    available = {k: scores[k] for _, k in rows if k in scores}
    best = max(available.values(), default=None)
    leaders = [k for k in available if available[k] == best]
    show_counts = len({s[:2] for s in available.values()}) > 1
    specs, lines = [], []
    for y, kind in rows:
        score = available.get(kind)
        star = kind in leaders and len(leaders) < len(available)
        if score is None:
            label = "No data"
        else:
            high, mid, typical = score
            if show_counts:
                label = f"{mid} at 1+ div" if mid else f"{len(groups[kind])} priced"
                if high:
                    label = f"{high} at 5+ div   ·   {label}"
            else:
                price = (format_price(typical, prices.rates) if prices.rates.get("exalted")
                         else f"{typical:.3g} div")
                label = f"Median {price}"
            # A real name and price are useful even when no unique reaches one Divine.
            top, value = max(groups[kind].values(), key=lambda pair: pair[1])
            amount = (format_price(value, prices.rates) if prices.rates.get("exalted")
                      else f"{value:.3g} div")
            source = " (Scout)" if top.replace("’", "'").casefold() in prices.scout_prices else ""
            label += f"   ·   Top {top} {amount}{source}"
        mark = "★ " if star else ""
        specs.append((round(_LABEL_X*scale), y+round(10*scale), mark+label,
                      "#ffd75e" if star else "#f2e7cd", 13, "left"))
        lines.append(f"{mark}{kind}   {label}")
    if not leaders:
        title = "No unique prices for these rows · Run Sync.cmd"
    elif len(available) == 1:
        title = "Only one category priced · Run Sync.cmd"
    elif len(leaders) > 1:
        title = "Tied categories · " + ("see stars" if len(leaders) < len(available) else "no clear pick")
    else:
        runner_up = sorted(available.values(), reverse=True)[1]
        basis = ("most uniques at 5+ div" if best[0] > runner_up[0] else
                 "most uniques at 1+ div" if best[1] > runner_up[1] else "higher median")
        title = f"Pick {leaders[0]}   ·   {basis}"
    notes = [title]
    if leaders:
        scope = "Partial prices" if len(available) < len(rows) else "Market comparison"
        notes.append(f"{scope} · Drop odds unknown")
        ages = [t for t in (prices.fetched_at, prices.scout_at if used_scout else 0) if t]
        source = " · Includes Scout" if used_scout else ""
        notes.append(f"{prices.league}{source}   ·   {price_age_text(min(ages, default=0))}")
    # A four-row summary used to cover rows five and six on the next scan.
    bottom = max(rows[-1][0], round(_SIXTH_ROW_Y*scale))
    totals = [(round(314*scale), bottom+round((54+i*30)*scale), text,
               (max(10, round((17 if i == 0 else 15)*scale)), max(16, round(26*scale))))
              for i, text in enumerate(notes)]
    return specs, totals, notes + lines
