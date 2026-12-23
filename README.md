# Exalted

An unofficial, local-first price overlay for Path of Exile 2 on Windows. **Alpha.** It uses compact dark labels with gold borders, panel totals and a star on the highest estimated reward. Its primary test layout is **2560 × 1440, Windowed Fullscreen, 175% Windows scaling**.

## First run

1. Download the [source ZIP](https://github.com/hamad-sj/Exalted/archive/refs/heads/main.zip) and extract it. Review the scripts before running them.
2. Install 64-bit [Python 3.13 for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk. Enable the option to add Python to PATH. Use the English game client and install English Windows OCR for text recognition.
3. Open **Setup.cmd** as a regular user. This creates a local virtual environment and installs pinned, hash-checked binary wheels from PyPI. Stop if a hash check fails.
4. Open **Sync.cmd** to cache public market data and icons for **Conquerors of Wraeclast**. The first sync can take several minutes and fetch over a thousand icons. For a different league, launch **Exalted.cmd** once first, close its console, edit the `league` field in `%LOCALAPPDATA%\Exalted\config.json`, then sync.
5. Open **Exalted.cmd** and leave its console running. Switch to PoE2 in Windowed Fullscreen on your primary display. Hide notifications and other windows, open the inventory and press **Ctrl+F** for one visible scan. For a quick check, hover over a known currency stack and press **Ctrl+E**. Close the console to quit.

The overlay works from the local cache. Run **Sync.cmd** again for newer data, then press **Ctrl+Shift+R** to reload prices. Restart after changing leagues or replacing icons. Sync respects a minimum one-hour price cache and reuses downloaded icons.

## Exalt Eye item icons

Exalted uses the same item images as Exalt Eye for recognition, hover checks, the currency exchange and F6–F10 panels. Exalt Eye's source ZIP excludes the item cache. You can use **Sync.cmd** without installing or running Exalt Eye.

If you already have an Exalt Eye cache, **Sync.cmd** looks for a sibling folder called `exalt-eye-main`, `exalt-eye` or `Exalt Eye` containing `icons/manifest.json`. For any other location, run this in PowerShell from the Exalted folder after setup, replacing the example path.

```powershell
.\.venv\Scripts\python.exe -E -s -B -X utf8 sync.py --icons-from "D:\Games\Exalt Eye\icons"
```

Sync compares each name and image URL against the market data. It copies matching, decodable PNG or WebP files and fetches missing images from the approved public sources. It leaves the original folder untouched, skips scripts and template archives, and rebuilds recognition templates locally. Missing art leaves the price text visible. Only use a cache you trust, since matching metadata cannot prove the artwork is genuine.

## Reading the overlay

Panels size their text and icons to the display. At 2560 × 1440 with 175% Windows scaling, most panels use 24-pixel text. Long lists use slightly smaller text and show a scrollbar if needed. Drag the heading to move a panel.

Scan labels use shorter currency names where space is tight. **c** means Chaos Orb, **ex** or **e** means Exalted Orb, and **d** means Divine Orb. The star marks the highest estimated reward.

## Shortcuts

| Key | Action |
| --- | --- |
| Ctrl+F | Scan the visible primary display once while the focused game fills it. Label recognized inventory, stash and reward items. |
| Ctrl+Shift+F | Scan only the game window once. Some graphics configurations return a blank frame. |
| Ctrl+E | Copy the hovered item once and check a stack or compare rare and magic gear locally. This replaces the clipboard. |
| F3 | Edit and save shortcuts. Keys also reach the game and may conflict with other tools. |
| F4 | See exchange rates and stacks to consider selling for chaos. |
| F6 / F7 / F8 / F9 / F10 | Currency, Expedition, Ritual, Abyss and Breach panels. |
| F11 / Shift+F11 | View loot statistics or begin the next map. |
| Ctrl+Shift+R | Reload prices from disk. |
| Esc or click in game | Clear scan labels. |

Upgrading from the original defaults swaps the two scan shortcuts at startup. Custom and disabled scan bindings stay in place. Use **F3** to check or change either shortcut. PoE2 also receives the keys, so Ctrl+F can focus stash search.

Keep the tooltip visible for up to a second after pressing **Ctrl+E**. Exalted sends one copy request and waits up to 800 ms for fresh clipboard data. It reads automatically only when PoE2 owns the new copy. If Windows reports no owner, **Paste copied item** lets you explicitly submit that same copy. Skip this option if you are unsure what was copied. Exalted rejects another app's copy and cancels the paste if the clipboard changes.

Successful stack checks add the priced stack to the loot session. Checking the same stack twice counts it twice. Gear comparisons and scans leave loot totals alone. Reset the session from F11 when starting a new run.

## Rare and magic gear

**A fresh installation has no gear sales.** Exalted has no market-wide sales feed. Sync.cmd supplies exchange rates and other item prices. It cannot populate gear sales. No account connection is required.

Hover an identified item and press **Ctrl+E**. The compact panel shows a single estimated market value or **Unavailable**. **Expand** shows confidence, comparable local sales, original prices and sale times in your local time zone. **Collapse** returns to the compact view.

Two ways to provide data are supported.

- For an actual completed transaction, check the exact piece, choose **Expand → Record sale**, enter the price and local sale time, then click **Confirm sale**. For example, `45 ex 2026-12-23 18:30` records a sale at 6:30 pm that day. Use `ex`, `chaos` or `div`. Only enter real trades from the last week. The local file `%LOCALAPPDATA%\Exalted\recorded_sales.json` stores the comparison stats, item name, league, time and price. It excludes the raw clipboard and player names from trade history.
- If you already have a trusted [v1 sales feed](https://api.igrorik.com/v1/docs) JSON export, place it at `%LOCALAPPDATA%\Exalted\sales.json` and check the item again. Use a JSON object with an `events` array, up to 8 MB. Each event needs a unique `event_id`, `game` of `poe2`, matching `league`, `trade_history` or `trade_history_backfill` detection method, timestamped `sold_at` with time zone, `price.amount`, `price.currency` (exalted, chaos or divine) and the detailed `item.json` object. Exalted reads this file locally and never contacts that service. Keep credentials out of the file.

The estimate is the median of the latest 3–20 matching sales within seven days. Mixed currencies use cached rates. Matching checks rarity, base, item level within five levels, corruption, socket count, visible socket effects, defences or weapon properties and modifier rolls. The comparison uses effects present in copied text. It cannot identify every socketed object or infer its resale value. Magic affixes can obscure the base and prevent matches.

Confidence is a heuristic based on sample size, similarity and price spread. Local history can be biased, even with high confidence. Imported and manually reported sales are trusted inputs. Exalted cannot independently verify them. Asking prices, disappeared listings and loot checks never count as sales.

## Privacy and limits

- The overlay checks the foreground window title and executable name, polls configured keys while the game is active, and processes captures in memory. Visible scan (Ctrl+F by default) can include notifications or other content visible over the game on the primary display. Window scan (Ctrl+Shift+F by default) reads only the game window. There is no automatic switch or second capture. It uses Windows OCR locally. It checks clipboard sequence and ownership before reading copied text. The clipboard may still be saved by Windows clipboard history.
- Settings, price snapshots, icons, recognition templates and loot history stay in `%LOCALAPPDATA%\Exalted`. Delete that directory to reset all local state, including loot. No administrator rights, session cookies, process memory reads, global keyboard hooks, telemetry or automatic code updates are required.
- The separate sync script sends public HTTPS requests to `poe.ninja`, `assets.poe.ninja` and `web.poecdn.com`. These services can see normal network metadata such as your IP address. Screenshots and clipboard text are excluded. The **Open trade website** button opens the official site in your default browser without passing item data.
- Prices are indicative. Art shared by several items, stack digits, partial caches, custom layouts and scaling can cause missed or incorrect labels. Confirm valuable trades manually. A blank game capture is not retried against the desktop.
- This is an independent project. It has no endorsement from Grinding Gear Games. Review current game rules before use.

## Verification

After setup, run `.venv\Scripts\python.exe -B -X utf8 check.py` from the project directory. The offline suite covers layout geometry, recognition decisions, price conversion, cache behavior, loot totals and foreground guards. Network and game interactions are simulated. Live game capture, OCR accuracy and current market responses still need validation on a playing PC.

Adapted from [Exalt Eye](https://github.com/exalteye-poe2/exalt-eye/tree/68f70ae8f8ca6503eed01d1a076ca5d7798b773d) under the [MIT license](LICENSE). The original copyright notice is preserved. This repository distributes source code and tests. Game assets and player screenshots are excluded.
