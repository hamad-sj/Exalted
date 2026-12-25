"""Advisory spending checks for one manual action. No sale-value inference."""
from dataclasses import dataclass

import general_score

DEFAULT_LIMIT = 5.0
MAX_QUOTE_MINUTES = 60


@dataclass(frozen=True)
class Verdict:
    kind: str
    why: str

    @property
    def label(self):
        return {
            "yes": "Worth improving",
            "skip": "Keep as-is",
            "test": "One cheap test only",
            "risk": "Consider one risky try",
            "wait": "Wait before spending",
            "adapt": "Skip the exact craft",
        }[self.kind]


def _repair(item, plan, quotes, limit, selected, for_build):
    methods = (selected,) if selected else plan.repairs
    priced = [(quotes.total(m.materials), m) for m in methods]
    known = [(cost, m) for cost, m in priced if cost is not None]
    if not known:
        return Verdict("wait", "No complete repair price. Check the exchange first.")
    cost, method = min(known, key=lambda pair: pair[0])
    subject = "This try" if selected else "Lowest quoted try" if len(known) < len(priced) else "Cheapest try"
    risk = {
        "mark": "a miss is permanent",
        "lowest": "the replacement is random",
        "random": "you could lose a useful roll",
    }[method.removal]
    if cost > limit:
        return Verdict("skip", f"{subject} exceeds your limit at {quotes.format(cost)}. {risk.capitalize()}.")
    rating = general_score.assess(item)
    if not rating or rating.partial or rating.score is None:
        return Verdict("wait", "Check the missing mod tiers before risking a full item.")
    keep = any(status == "Keep" for status, _ in plan.mods)
    if (for_build and not keep) or rating.score < (65 if for_build else 75):
        return Verdict("skip", f"{rating.label}. Save your currency. {risk.capitalize()}.")
    # A higher budget never converts random removal into a safe recommendation.
    targeted = [(price, m) for price, m in known if price <= limit and m.removal != "random"]
    if not targeted:
        return Verdict("skip", "A random removal could destroy a useful roll. Keep the current mods.")
    price, choice = min(targeted, key=lambda pair: pair[0])
    return Verdict("risk", f"{choice.materials[0]} route costs {quotes.format(price)}. "
                   "Verify the target first. The new roll is random.")


def decide(item, plan, quotes, limit=DEFAULT_LIMIT, *, selected=None, for_build=False, fresh=False):
    if plan.leveling:
        return Verdict("adapt", "Use the leveling preview to see what this base can roll.")
    if not plan.repairs and not plan.steps:
        return Verdict("skip", "No recommended next step for this goal.")
    if quotes.age_minutes is not None and quotes.age_minutes >= MAX_QUOTE_MINUTES:
        return Verdict("wait", "Prices are at least an hour old. Check the exchange before spending.")
    if quotes.status.startswith("Checking"):
        return Verdict("wait", "Checking material prices…")
    if plan.repairs:
        return _repair(item, plan, quotes, limit, selected, for_build)

    step = plan.steps[0]
    cost = quotes.total(step.materials) if step.materials else None
    if cost is None:
        return Verdict("wait", "The next step has a missing price. Check the exchange first.")
    amount = quotes.format(cost)
    if cost > limit:
        return Verdict("skip", f"The next step costs {amount}, above your per-try limit.")
    if step.risky:
        return Verdict("skip", f"At {amount}, changing existing mods risks a worse item.")
    # A new base must be judged independently of the item being hovered.
    if fresh or item.rarity == "Normal":
        if cost > 1:
            return Verdict("skip", "No rolls to protect yet. Start with a cheaper test.")
        return Verdict("test", f"Spend {amount} to see the first roll, then rescan.")

    rating = general_score.assess(item)
    if not rating or rating.score is None or rating.partial or len(rating.rows) != plan.count:
        return Verdict("wait", "Check the advanced mod details before spending on this item.")
    if not rating.open_slots:
        return Verdict("skip", "No open slot. Keep your current rolls.")
    keep = any(status == "Keep" for status, _ in plan.mods)
    if for_build and not keep:
        if cost <= 1 and item.rarity == "Magic" and plan.count == 1:
            return Verdict("test", f"No guide match yet. Try {amount} once and rescan.")
        return Verdict("skip", "No current roll meets the guide. Look for a closer base.")
    if rating.score < 60 and not (for_build and keep):
        return Verdict("skip", f"{rating.label}. Start with stronger rolls before spending.")
    if for_build:
        why = "Keeps a guide match"
    elif rating.synergies:
        why = rating.synergies[0]
    else:
        why = rating.label
    if rating.score >= 70 or (for_build and keep and rating.score >= 60):
        return Verdict("yes", f"{why}. Add one roll for {amount} and rescan.")
    if cost <= 1:
        return Verdict("test", f"{why}. Try {amount} once before investing more.")
    return Verdict("skip", f"{rating.label}. Look for a stronger base before spending over 1 ex.")
