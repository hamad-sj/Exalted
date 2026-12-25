"""Crafting panel. All network and disk cache work runs off the Tk thread."""
from collections import Counter
from dataclasses import dataclass, field
import queue
import http.client
import threading
import tkinter as tk

import craft_catalog as db
import craft_prices
import craft_rules
import craft_value
import crafting
import general_craft
import general_score

GREEN, RED, BLUE = "#83df9c", "#ff9185", "#9bc9ec"
BAND, STRIPE = "#382b1a", "#211b14"


@dataclass
class View:
    item: object
    target: object
    fresh: bool
    book: craft_prices.PriceBook
    route: crafting.Plan = field(init=False)
    quotes: craft_prices.Quotes = field(default_factory=lambda: craft_prices.Quotes({}, None, "Checking prices…"))
    tab: str = "Next"
    started: bool = False
    selected: craft_rules.Method | None = None
    original: object = None
    icons: dict = field(default_factory=dict)

    def __post_init__(self):
        self.route = self._plan()

    def _plan(self, pool=None, prices=None):
        if self.target is None:
            return general_craft.plan(self.item, pool, self.book.league)
        return crafting.plan(self.item, self.target, self.fresh, pool, prices, self.book.league)

    def load(self, app, body):
        if self.started:
            return
        self.started = True
        results = queue.Queue()
        slug = (general_score.pool_slug(self.item) if self.target is None
                else crafting.slug_for(self.item, self.target))

        def work():
            route = self.route
            pool = db.bundled(slug)
            if slug and not pool and (self.fresh or not (self.item.corrupted or self.item.mirrored)):
                try:
                    pool = db.get_pool(slug)
                    route = self._plan(pool)
                except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
                        http.client.HTTPException, OverflowError):
                    pass
            names = [m for s in route.steps + route.options for m in s.materials]
            names.extend(m for method in route.repairs for m in method.materials)
            if names:
                compare = self.target is not None and any(m.endswith(" Exaltation") for m in names)
                if compare:
                    names.extend(crafting.omen(s, "Exaltation") for s in ("P", "S"))
                for live in (False, True):
                    quotes = self.book.fetch(names, live=live)
                    if compare:
                        route = self._plan(pool, quotes.prices)
                    results.put((route, quotes, live))
            else:
                results.put((route, craft_prices.Quotes({}, None, ""), True))

        def poll():
            # Navigation, another scan or Escape must never reopen an old view.
            if getattr(app.guide_table, "craft_view", None) is not self or app.root.state() == "withdrawn":
                return
            finished = False
            if not results.empty():
                while not results.empty():
                    self.route, self.quotes, finished = results.get_nowait()
                _refresh(app, body, self, True)
            if not finished:
                app.root.after(90, poll)

        threading.Thread(target=work, daemon=True).start()
        app.root.after(90, poll)


def _refresh(app, body, view, preserve=False):
    pos = app.viewport.yview()[0] if preserve else 0
    app._layout_body(body, None, view)
    app.viewport.yview_moveto(pos)
    app.root.update_idletasks()
    app._center_panel()
    app.root.update_idletasks()
    app._update_panel_bounds()


def table(app, body, view):
    frame = tk.Frame(app.viewport, bg=app.BG)
    frame.craft_view = view
    plan, quotes = view.route, view.quotes
    pitch = app.body_fonts[0].metrics("linespace")
    width = min(32 * pitch, app.root.winfo_screenwidth() - 110)
    edge = int(5.6 * pitch)
    bold = ("Segoe UI", -round(pitch * .73), "bold")
    frame.columnconfigure(0, minsize=width - edge)
    frame.columnconfigure(1, minsize=edge)
    row = 0

    manifest = None

    def icon(label, name):
        nonlocal manifest
        if name not in view.icons:
            if manifest is None:
                manifest = app._craft_manifest()
            app._icon_column(label, [name], max(16, round(pitch * 1.08)), manifest=manifest)
            view.icons[name] = label.icon_column
        else:
            label.configure(image=view.icons[name] or "", compound="left")

    def line(left, right="", color=None, bg=None, strong=False, right_color=None, material=None,
             right_action=None):
        nonlocal row
        for col, text in enumerate((left, right) if right else (left,)):
            action = right_action if col else None
            widget = tk.Button if action else tk.Label
            options = dict(command=action, cursor="hand2", relief="flat", activebackground=BAND,
                           activeforeground=app.ACCENT, bd=0) if action else {}
            label = widget(frame, text=text, anchor="e" if col else "w", **options,
                             font=bold if strong or col else app.control_font,
                             fg=(right_color if col else color) or color or app.FG,
                             bg=bg or app.BG, justify="right" if col else "left",
                             wraplength=(edge if col else width - (edge if right else 0)) - 22,
                             padx=10, pady=4)
            if material and col==0:
                label.configure(wraplength=width - (edge if right else 0) - 36 - round(pitch * 1.08))
                icon(label, material)
            label.grid(row=row, column=col, columnspan=1 if right else 2, sticky="nsew")
            label.bind("<MouseWheel>", app._scroll_body)
        row += 1

    def switch(tab):
        view.tab = tab
        _refresh(app, body, view)

    def select(method):
        view.selected = method
        switch("Next")

    limit = getattr(app, "craft_limit", craft_value.DEFAULT_LIMIT)

    def change_limit():
        from tkinter.simpledialog import askfloat
        amount = askfloat("Crafting limit", "Max ex for one attempt (0 to spend nothing)."
                          "\nApplies to both modes until you exit.", initialvalue=limit,
                          minvalue=0, maxvalue=1000000, parent=app.root)
        if (amount is not None and 0 <= amount <= 1000000
                and getattr(app.guide_table, "craft_view", None) is view):
            app.craft_limit = amount
            switch("Next")

    def level_dialog():
        from tkinter.simpledialog import askinteger
        value = askinteger("Character level", "Your current level (1–100). Enter 0 to clear.",
                           initialvalue=getattr(app, "character_level", None), minvalue=0,
                           maxvalue=100, parent=app.root)
        if value is not None and getattr(app.guide_table, "craft_view", None) is view:
            app.character_level = value or None
            switch("Next")

    def adapt():
        other = View(view.item, plan.leveling, False, view.book, original=view.target)
        _refresh(app, body, other)

    def button(text, command):
        nonlocal row
        button = tk.Button(frame, text=text, command=command, fg=app.ACCENT,
                           activebackground=BAND, activeforeground=app.FG, cursor="hand2",
                           bg=STRIPE, relief="flat", font=app.control_font, pady=4)
        button.grid(row=row, column=0, columnspan=2, sticky="ew", pady=2)
        button.bind("<MouseWheel>", app._scroll_body)
        row += 1

    def preview():
        revised = plan.alternative
        changes = " · ".join(f"{a} → {b}" for a, b in zip(view.target.mods, revised.mods) if a != b)
        other = View(view.item, revised, view.fresh, view.book)
        _refresh(app, body + "\nAdjusted target · " + changes + "\nTrade still uses the original build.", other)

    def cost(names):
        return quotes.format(quotes.total(names)) if names else ""

    def step(s, prefix):
        line(prefix + s.title, cost(s.materials), RED if s.risky else app.ACCENT,
             BAND if prefix.startswith("1 ") else STRIPE, True)
        for mat in s.materials:
            line(mat, cost([mat]) if len(s.materials)>1 else "", color=BLUE, material=mat)
        line(s.detail)

    line(body, color=app.MUTED)
    if view.target is not None and not view.fresh:
        required = view.item.required_level
        current = getattr(app, "character_level", None)
        label = f"Requires level {required}" if required else "Equip level unknown"
        button(label + "     ·     " + (f"Character {current}   (change)" if current else "Set character level"),
               level_dialog)
        if current and required and current < required:
            line(f"Wait until level {required} or rescan a wearable base to get a leveling plan.",
                 color=RED, bg=BAND, strong=True)
            return frame
        if current:
            line("Recheck level and attributes after each roll. A new mod can raise requirements.", color=app.MUTED)
    if view.original:
        button("Leveling plan    ·    Return to exact guide", lambda: _refresh(app, body,
               View(view.item, view.original, False, view.book)))
        line("Trade still opens the original build.", color=app.MUTED)
    verdict = None
    if view.tab == "Next":
        verdict = craft_value.decide(view.item, plan, quotes, limit, selected=view.selected,
                                     fresh=view.fresh, for_build=view.target is not None)
        accent, backdrop = {"skip": (RED, "#361d18"), "yes": (GREEN, "#152d21")}.get(
            verdict.kind, (app.ACCENT, BAND))
        if plan.steps or plan.repairs:
            line(verdict.label + "   ·   " + verdict.why, "Limit " + quotes.format(limit) + "  ›",
                 color=accent, bg=backdrop, strong=True, right_color=app.ACCENT, right_action=change_limit)
        else:
            line(verdict.label + "   ·   " + plan.reason, color=accent, bg=backdrop, strong=True)
    if verdict is None or plan.steps or plan.repairs:
        line(plan.reason, color=app.ACCENT, bg=BAND, strong=True)
    if plan.note and view.tab=="Next" and not view.selected:
        line(plan.note, color=app.MUTED)
    if plan.leveling and view.tab=="Next":
        changed = [f"{a}  →  {b} or better" for a,b in zip(view.target.mods, plan.leveling.mods) if a!=b]
        for change in changed:
            line(change, color=GREEN)
        button(f"Use this item   ·   Adapt to iLvl {view.item.item_level}", adapt)
    if view.fresh and view.target is not None:
        line("Check the base’s required level and attributes before buying.", color=app.MUTED)
    if plan.alternative:
        tk.Button(frame, text="Preview attainable ring rolls", command=preview, relief="flat",
                  fg=app.ACCENT, bg=STRIPE).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1
    names = [mat for s in plan.steps for mat in s.materials]
    if len(plan.steps) > 1 and (view.target is not None or sum(bool(s.materials) for s in plan.steps) > 1):
        total = quotes.total(names)
        amount = cost(names)
        if total is not None and quotes.rate and total > quotes.rate:
            amount += f" · {total/quotes.rate:.2f} div"
        if total is None:
            amount = "incomplete"
        summary = "One pass  " + amount + "  (no retries)"
        line(summary,
             color=app.MUTED if total is not None else app.ACCENT, strong=True)
    bar = tk.Frame(frame, bg=app.BG)
    bar.grid(row=row, column=0, columnspan=2, sticky="ew", pady=5)
    row += 1
    tabs = ["Next"]
    if len(plan.steps) > 1 and view.target is not None:
        tabs.append("Steps")
    if plan.mods or view.item.implicit_mods:
        tabs.append("Mods")
    if names or plan.options or plan.repairs:
        tabs.append("Materials")
    if plan.options:
        tabs.append("Options")
    for tab in tabs if len(tabs) > 1 else ():
        active = tab == view.tab
        tk.Button(bar, text=tab, command=lambda key=tab: switch(key), relief="flat", cursor="hand2",
                  activebackground=BAND, activeforeground=app.FG, font=app.control_font,
                  padx=8, pady=5, fg=app.BG if active else app.MUTED, bg=app.ACCENT if active else STRIPE
                  ).pack(side="left", padx=(0, 5), fill="x", expand=True)
    if plan.repairs and view.tab=="Next":
        if view.selected is None:
            line("Select a method   ·   Lowest known cost first", "Per try", color=app.MUTED, strong=True)
            for method in craft_rules.ordered(plan.repairs, quotes):
                # Bind by identity so a price refresh cannot change the chosen recipe.
                group = tk.Frame(frame, bg=STRIPE)
                group.grid(row=row, column=0, columnspan=2, sticky="ew", pady=2)
                row += 1
                pick = lambda event=None, m=method: select(m)
                title = tk.Button(group, command=pick, text=method.title + "   ›", anchor="w",
                                  fg=app.ACCENT, bg=STRIPE, font=bold, relief="flat", cursor="hand2",
                                  activebackground=BAND, activeforeground=app.FG, padx=8, pady=1)
                title.grid(row=0, column=0, sticky="ew")
                group.columnconfigure(0, weight=1)
                price = quotes.total(method.materials)
                cost_color = RED if price is not None and price > limit else app.FG
                amount = tk.Label(group, text=cost(method.materials), font=bold, fg=cost_color,
                                  anchor="e", bg=STRIPE, padx=10, cursor="hand2")
                amount.grid(row=0, column=1, sticky="e")
                amount.bind("<Button-1>", pick)
                title.bind("<MouseWheel>", app._scroll_body)
                amount.bind("<MouseWheel>", app._scroll_body)
                # The two names wrap independently on a narrow display.
                for n, mat in enumerate(method.materials):
                    label = tk.Label(group, text=mat, font=app.control_font, fg=BLUE,
                                     bg=STRIPE, anchor="w", padx=9, pady=2, cursor="hand2",
                                     wraplength=(int(width * (.59 if n==0 else .41)) - 56
                                                 if len(method.materials)>1 else width-60))
                    label.grid(row=1, column=n, columnspan=3-len(method.materials), sticky="ew")
                    icon(label, mat)
                    label.bind("<Button-1>", pick)
                    label.bind("<MouseWheel>", app._scroll_body)
            if any(quotes.total(m.materials) is None for m in plan.repairs):
                line("—   Missing price. Check the exchange before spending.", color=app.MUTED)
        else:
            m = view.selected
            button("‹   Compare methods", lambda: select(None))
            line(m.title, cost(m.materials), color=app.ACCENT, bg=STRIPE, strong=True)
            line(m.risk, color=RED, strong=True)
            for mat in m.materials:
                line(mat, cost([mat]), color=BLUE, material=mat)
            for n, instruction in enumerate(m.steps,1):
                line(f"{n}    {instruction}", bg=STRIPE if n%2 else app.BG)
            shortcut = app.cfg.get("hotkey_price_check") or app.cfg.get("hotkey_guide") or "guide hotkey"
            line(f"After a roll, rescan with {shortcut.title()} → Improve.", color=app.MUTED)
    elif view.tab == "Mods":
        if not view.fresh and view.item.rarity != "Unique":
            line(f"Explicit mods {plan.count}   ·   Prefixes {plan.prefixes}   ·   Suffixes {plan.suffixes}",
                 color=app.MUTED)
        colors = {"Keep": GREEN, "Aim": app.ACCENT, "Locked": RED, "Upgrade": "#ffac87", "Reroll": BLUE,
                  "Replace": RED, "Weak": "#ffac87"}
        if not view.fresh:
            for implicit in view.item.implicit_mods:
                line(implicit + " · outside explicit slots", "Implicit", color=BLUE)
        for i, (status, text) in enumerate(plan.mods):
            line(text, status, bg=STRIPE if i % 2 == 0 else app.BG,
                 right_color=colors.get(status, app.MUTED))
        if any(status == "Extra" for status, _ in plan.mods):
            line("Extra rolls may still be useful. Only replace them if they block a goal.", color=app.MUTED)
    elif view.tab == "Materials":
        for m in craft_rules.ordered(plan.repairs, quotes):
            line(m.title, cost(m.materials), color=app.ACCENT, bg=BAND, strong=True)
            for mat in m.materials:
                line(mat, cost([mat]), color=BLUE, material=mat)
        for i, (name, qty) in enumerate(Counter(names).items()):
            line(f"{qty} × {name}   ·   {cost([name])} each", cost([name] * qty),
                 bg=STRIPE if i % 2 == 0 else app.BG, right_color=app.ACCENT, material=name)
        if plan.options:
            line("Alternatives · excluded from total", color=app.ACCENT, bg=BAND, strong=True)
            for mat in dict.fromkeys(m for s in plan.options for m in s.materials):
                line(mat, cost([mat]), material=mat)
        line("— means no quote. The estimate excludes the base, retries and optional choices.", color=app.MUTED)
    elif view.tab == "Options":
        line("Alternatives · excluded from total", color=app.ACCENT, bg=BAND, strong=True)
        for s in plan.options:
            step(s, "")
    elif plan.steps:
        visible = plan.steps if view.tab == "Steps" or view.target is None else plan.steps[:1]
        for i, s in enumerate(visible, 1):
            step(s, f"{i}   ")
        if any(m.startswith("Omen of ") for s in visible for m in s.materials):
            line("Activate only the listed Omens before using currency.", color=app.MUTED)
        shortcut = app.cfg.get("hotkey_price_check") or app.cfg.get("hotkey_guide") or "guide hotkey"
        line(f"After each roll, rescan with {shortcut.title()} → Improve. Stop on a miss.", color=app.MUTED)
    elif plan.options:
        line("No safe guaranteed change. See Options for risks and prices.", color=app.MUTED)
    if (view.target is not None and not view.fresh and view.tab in ("Next", "Options", "Steps")
            and any(s.risky for s in plan.steps + plan.options)):
        rating = general_score.assess(view.item)
        if rating and rating.protect:
            line("Protect   ·   " + "   ·   ".join(rating.protect), color=GREEN)
    if view.tab != "Mods" and (names or plan.options or plan.repairs):
        line("poe.ninja  ·  " + view.book.league + "  ·  " + quotes.status, color=app.MUTED)
    view.load(app, body)
    return frame
