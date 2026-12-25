"""Compare explicit rolls against a guide, without inferring DPS or market value."""
from dataclasses import dataclass
import re

NUMBER = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?%?")
LOWER = re.compile(
    r"\bevery #|\b(?:increased|additional) (?:damage taken|mana cost|skill cost|attribute requirements)"
    r"|\breduced (?:maximum (?:life|mana|energy shield)|movement speed|attack speed|resistances)"
    r"|\blose #|\btake #|\benemies .*gain #", re.I)


@dataclass(frozen=True)
class Row:
    label: str
    actual: str
    goal: str
    status: str


@dataclass(frozen=True)
class Comparison:
    rows: tuple[Row, ...]
    score: int | None
    worst: str


def _mod(text):
    text = " ".join(text.replace("−", "-").split())
    text = re.sub(r"(?<=\d)[-–](?=\d)", " to ", text)
    rolls = NUMBER.findall(text)
    pattern = NUMBER.sub(lambda m: "#%" if m[0].endswith("%") else "#", text)
    key = pattern.casefold()
    if (key.startswith("adds # to #") or key == "# to # physical thorns damage") and len(rolls) == 2:
        value = sum(float(r) for r in rolls) / 2
        display = "–".join(rolls)
        label = pattern.replace("Adds # to # ", "Added ").removeprefix("# to # ")
    elif rolls:
        # Keep constants such as "retain 40% of Glory" in the matching key.
        interval = re.search(r"\bevery (\d+(?:\.\d+)?) seconds?", text, re.I)
        if interval:
            start, end = interval.span(1)
        else:
            start, end = NUMBER.search(text).span()
        display = text[start:end]
        value = float(display.rstrip("%"))
        label = text[:start] + ("#%" if display.endswith("%") else "#") + text[end:]
        key = label.casefold()
        label = re.sub(r"^#%? (?:to )?", "", label)
    else:
        label, display, value = text, "Yes", 1
    return key, label[:1].upper() + label[1:], display, -value if LOWER.search(pattern) else value


def compare(item, target):
    remaining = [_mod(line) for line in item.explicit_mods]
    rows, credits = [], []
    for goal in target.mods:
        key, label, expected, desired = _mod(goal)
        index = next((i for i, mod in enumerate(remaining) if mod[0] == key), None)
        if index is None:
            actual, status, credit = "—", "Missing", 0
        else:
            _, _, actual, value = remaining.pop(index)
            status = "Equal" if value == desired else "Better" if value > desired else "Worse"
            if value >= desired:
                credit = 1
            elif desired > 0:
                credit = max(0, value / desired)
            else:
                credit = desired / value
        credits.append(credit)
        rows.append(Row(label, actual, expected, status))
    rows.extend(Row(label, display, "—", "Extra") for _, label, display, _ in remaining)
    score = round(100 * sum(credits) / len(credits)) if credits else None
    worst = rows[credits.index(min(credits))].label if credits and min(credits) < 1 else ""
    if worst and score == 100:
        score = 99
    return Comparison(tuple(rows), score, worst)
