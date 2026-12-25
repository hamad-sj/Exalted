"""Tk widgets for the gear guide. Network work runs outside the Tk event loop."""
import queue
import threading
import tkinter as tk
import urllib.error

import gear_guide
import general_score


def comparison_table(app, body, comparison):
    frame = tk.Frame(app.viewport, bg=app.BG)
    font = app.body_fonts[0]
    pitch = font.metrics("linespace")
    screen = app.root.winfo_screenwidth()
    wrap = max(160, min(28 * pitch, screen - 18 * pitch - 100))
    colors = {"Better": "#83df9c", "Worse": "#ff8b80", "Missing": "#ffb090",
              "Extra": "#9bc9ec", "Equal": app.FG}

    def cell(text, row, column, fg, bg, span=1, bold=False):
        label = tk.Label(frame, text=text, fg=fg, bg=bg, justify="left",
                         font=("Segoe UI", -round(pitch * .72), "bold") if bold else app.control_font,
                         anchor="w" if column == 0 else "e", padx=9, pady=4,
                         wraplength=wrap + 12 * pitch if span > 1 else wrap if not column else pitch * 6)
        label.grid(row=row, column=column, columnspan=span, sticky="nsew")
        label.bind("<MouseWheel>", app._scroll_body)

    cell(body, 0, 0, app.MUTED, app.BG, 4)
    if isinstance(comparison, general_score.Assessment):
        cell("   ·   ".join((comparison.stage, *comparison.synergies)), 1, 0, app.ACCENT, "#362a1b", 4, True)
        cell(comparison.note, 2, 0, app.MUTED, app.BG, 4)
        for col, text in enumerate(("Explicit modifier", "Slot", "Tier", "Strength")):
            cell(text, 3, col, app.ACCENT, "#362a1b", bold=True)
        for i, row in enumerate(comparison.rows, 4):
            bg = "#201a13" if i % 2 == 0 else "#18140f"
            strength = row.strength
            color = (app.MUTED if strength is None else "#83df9c" if strength >= 80 else
                     app.ACCENT if strength >= 55 else "#ff9b88")
            tier = ("~" if row.inferred else "") + f"T{row.tier}" if row.tier else "—"
            cell(row.text + (" · fractured" if row.fractured else ""), i, 0, app.FG, bg)
            cell({"P": "Prefix", "S": "Suffix"}.get(row.side, "—"), i, 1, app.MUTED, bg)
            cell(tier, i, 2, color, bg, bold=True)
            cell(f"{strength}/100" if strength is not None else "—", i, 3, color, bg, bold=True)
        end = 4 + len(comparison.rows)
        if comparison.rows:
            cell("~T = inferred tier   ·   — = unknown   ·   Strength weighs tier, roll and utility.",
                 end, 0, app.MUTED, app.BG, 4)
        if comparison.protect:
            end += 1
            cell("Standout rolls   ·   " + "   ·   ".join(comparison.protect), end, 0,
                 "#83df9c", "#201a13", 4, True)
        cell("Check comparable listings and crafting costs before investing. Sale value is unverified.",
             end + 1, 0, app.MUTED, app.BG, 4)
        return frame
    for col, text in enumerate(("Explicit modifier", "Yours", "Guide", "Result")):
        cell(text, 1, col, app.ACCENT, "#362a1b", bold=True)
    for index, row in enumerate(comparison.rows, 2):
        bg = "#201a13" if index % 2 == 0 else "#18140f"
        color = colors[row.status]
        cell(row.label, index, 0, app.FG, bg)
        cell(row.actual, index, 1, color, bg, bold=True)
        cell(row.goal, index, 2, app.MUTED, bg)
        cell(row.status, index, 3, color, bg, bold=True)
    if comparison.worst:
        cell("Largest gap   ·   " + comparison.worst, len(comparison.rows) + 2, 0,
             app.ACCENT, app.BG, 4, bold=True)
    return frame


def edit_build(app, path, item=None):
    existing = getattr(app, "_build_win", None)
    if existing and existing.winfo_exists():
        existing.lift()
        existing.focus_force()
        return
    win = app._build_win = tk.Toplevel(app.root)
    win.title("Exalted · Gear and Crafting Guide")
    win.attributes("-topmost", True)
    win.configure(bg=app.BG, padx=20, pady=16)
    win.resizable(False, False)
    tk.Label(win, text="Gear and Crafting Guide", bg=app.BG, fg=app.ACCENT,
             font=app.heading_font).pack(anchor="w")
    tk.Label(win, text="Paste a public Mobalytics PoE 2 link with your build variant selected.",
             bg=app.BG, fg=app.MUTED).pack(anchor="w", pady=(6, 8))
    field = tk.Entry(win, width=65, font=app.control_font, bg="#2a2118", relief="flat",
                     fg=app.FG, insertbackground=app.FG)
    field.insert(0, app.guide.url if app.guide else gear_guide.EXAMPLE)
    field.pack(fill="x", ipady=6)
    field.selection_range(0, "end")
    status = tk.Label(win, text="", bg=app.BG, fg=app.MUTED, justify="left", wraplength=640)
    status.pack(anchor="w", pady=(10, 8))
    if app.guide:
        status.configure(text=f"Current   ·   {app.guide.name}\n{app.guide.variant}   ·   "
                              f"{len(app.guide.items)} targets")
    controls = tk.Frame(win, bg=app.BG)
    controls.pack(fill="x")
    results = queue.Queue()

    def download(url):
        try:
            build = gear_guide.import_build(url, path)
        except urllib.error.HTTPError as exc:
            results.put(f"Mobalytics returned HTTP {exc.code}. Check the link or try later.")
        except ValueError as exc:
            results.put(str(exc))
        except OSError:
            results.put("Could not download or save the guide. Check your connection and retry.")
        except Exception:
            results.put("Could not read this guide. Try another public build link.")
        else:
            results.put(build)

    def finish():
        try:
            result = results.get_nowait()
        except queue.Empty:
            win.after(80, finish)
            return
        save.configure(state="normal")
        field.configure(state="normal")
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        if isinstance(result, str):
            status.configure(text=result, fg="#ff8b80")
            return
        app.guide = result
        if item:
            app._gear_check(item, near_mouse=False)
            win.destroy()
        else:
            status.configure(text=f"Saved   ·   {result.variant}   ·   {len(result.items)} targets\n"
                                  "Close this window and hover gear in PoE2.", fg=app.GOOD)

    def submit(event=None):
        if str(save["state"]) == "disabled":
            return
        url = field.get().strip()
        status.configure(text="Reading build and trade links…", fg=app.MUTED)
        field.configure(state="disabled")
        save.configure(state="disabled")
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        threading.Thread(target=download, args=(url,), daemon=True).start()
        win.after(80, finish)

    save = tk.Button(controls, text="Import build", command=submit, bg="#392c1a",
                     fg=app.ACCENT, relief="flat", padx=12)
    save.pack(side="left")
    field.bind("<Return>", submit)
    win.update_idletasks()
    width, height = win.winfo_reqwidth(), win.winfo_reqheight()
    win.geometry(f"+{max(0, (win.winfo_screenwidth()-width)//2)}"
                 f"+{max(0, (win.winfo_screenheight()-height)//3)}")
    field.focus_force()
