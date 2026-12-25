# Exalted

An unofficial, local-first price and gear comparison overlay for Path of Exile 2 on Windows. **Alpha.** It uses compact dark labels with gold borders, panel totals and a star on the highest estimated reward. Its primary test layout is **2560 × 1440, Windowed Fullscreen, 175% Windows scaling**.

Check the installed version in the startup console, in **F3** settings, or by running `.\exalt.cmd --version` from PowerShell. See [CHANGELOG.md](CHANGELOG.md) for release history.

[Latest Windows release](https://github.com/hamad-sj/Exalted/releases/latest) · [All versions](https://github.com/hamad-sj/Exalted/releases)

## First run

1. Under **Assets**, download **Exalted-vX.Y.Z.zip** and extract it to a new folder. Review the scripts before running them.
2. Install 64-bit [Python 3.13 for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk. Enable the option to add Python to PATH. Use the English game client and install English Windows OCR for text recognition.
3. Open **Setup.cmd** as a regular user. This creates a local virtual environment and installs pinned, hash-checked binary wheels from PyPI. Stop if a hash check fails.
4. Open the numbered **Exalted-vX.Y.Z.cmd** launcher or the permanent **exalt.cmd** shortcut and leave its console running. Both sync public market prices and icons before starting the overlay. The first download can take several minutes. Future launches reuse downloaded icons. The minimum price cache is five minutes for Ritual and one hour for other categories. Longer server cache limits apply. If sync fails, the overlay starts with available cached data.
5. Switch to PoE2 in Windowed Fullscreen on your primary display. Press **F3** and choose **Link build** to set up the gear guide. To check a currency stack, hover it and press **Ctrl+E**. Close the console to quit.

The default league is **Conquerors of Wraeclast**. To change it, close the overlay, edit `league` in `%LOCALAPPDATA%\Exalted\config.json` and relaunch. To refresh prices during play, run **Sync.cmd** separately and press **Ctrl+Shift+R** in game after it finishes. Restart after replacing icons.

## Exalt Eye item icons

Exalted uses the same item images as Exalt Eye for recognition, hover checks, the currency exchange and F6–F10 panels. Exalt Eye's source ZIP excludes the item cache. You can use **Sync.cmd** without installing or running Exalt Eye.

If you already have an Exalt Eye cache, **Sync.cmd** looks for a sibling folder called `exalt-eye-main`, `exalt-eye` or `Exalt Eye` containing `icons/manifest.json`. For any other location, run this in PowerShell from the Exalted folder after setup, replacing the example path.

```powershell
.\.venv\Scripts\python.exe -E -s -B -X utf8 sync.py --icons-from "D:\Games\Exalt Eye\icons"
```

Sync compares each name and image URL against the market data. It copies matching, decodable PNG or WebP files and fetches missing images from the approved public sources. It leaves the original folder untouched, skips scripts and template archives, and rebuilds recognition templates locally. Missing art leaves the price text visible. Only use a cache you trust, since matching metadata cannot prove the artwork is genuine.

## Reading the overlay

Panels open in the center of the primary display and size their text and icons to the display. At 2560 × 1440 with 175% Windows scaling, most panels use 24-pixel text. Long lists use slightly smaller text and show a scrollbar if needed. Drag the heading to move a panel.

Scan labels use shorter currency names where space is tight. **c** means Chaos Orb, **ex** or **e** means Exalted Orb, and **d** means Divine Orb. The star marks the highest estimated reward.

## Extra unique prices

Run **Sync.cmd** to check both poe.ninja and [PoE2 Scout](https://poe2scout.com/). If Exalted is open, press **Ctrl+Shift+R** after sync finishes. The console shows how many unique names Scout added. Startup refreshes poe.ninja and reuses any recent Scout data. Only manual sync requests the additional public league feed.

Scout fills missing names for **Ctrl+E** and the **Ctrl+F** Runeshape comparison. Primary prices take priority. Scout estimates are labeled and excluded from loot totals and Ritual pickup references. Each league has its own cache. Scout refreshes at most once an hour, with a 24-hour cutoff. If the request fails or the Divine Orb rate is missing, existing unexpired quotes stay available. The number of additional names can be zero.

## Runeshape Combinations

Open the English book and press **Ctrl+F** with the rows visible. When the list offers unique categories, stars beside the rows mark the leading choices. Read the reason below the list. The ten armour and weapon labels have built-in recognition, including separate One Hand Mace and Two Hand Mace entries. Other supported categories rely on Windows OCR. Mixed or unreadable lists go through the usual item scanner.

**2 at 5+ div · 6 at 1+ div** means two distinct unique names reach 5 div and six reach 1 div, including the first two. Rows with no 5-div uniques show only the 1-div count. The comparison prioritizes the first count, then the second, then the median. If counts are identical across categories, labels show medians. A full tie or fewer than two priced categories gets no star. Missing prices are excluded. Run **Sync.cmd** then **Ctrl+Shift+R** if data is missing or old.

Each row shows the top priced name and its market estimate, even below 1 div. The scanner uses the cheapest qualifying quote per name from the local [poe.ninja stash feed](https://poe.ninja/docs/api), grouped by English [base types](https://poe2db.tw/us/Body_Armours). It skips unknown bases, flagged corrupted items, Runemastered and Runeforged bases and selected [reported restricted drops](https://goffmeta.com/poe-2/guides/boss-unique-drops). Market coverage and exclusions are incomplete. The star compares categories only. Exact reward eligibility, rarity weights and expected profit are unknown.

## Ritual Favours

Open Favours and press **Ctrl+F**. Keep the title and grid visible. The star marks the highest estimated stack or guide value on the board. Inventory prices stay separate. The short line below the grid names the top match. Hover the reward and press **Ctrl+E** before spending tribute.

- **Omens** use the synced poe.ninja price for your league multiplied by the detected stack size. **Sync** means there is no usable quote. Run **Sync.cmd** and restart the overlay to reload icons and prices. **F8** lists Ritual prices.
- **~** marks a fixed guide price in Divine Orbs. The Conquerors list starts with 18 estimates, including Mageblood and Headhunter, rounded down from [NecroHorde](https://necrohorde.com/economy) and cross-checked with [POE2WAY](https://www.poe2way.com/market/uniques) on December 25, 2026. Other leagues start with their own data.
- Sync adds every unique whose cheapest listed variant in the feed reaches 5 div, without a limit on the number of names. The first whole-divine estimate stays fixed unless a lower quote reduces it. Below 5 div the alert is removed. These references live in the local market cache and never change loot history or Ctrl+E prices.
- A match requires cached art and a clear lead over competing icons. Similar art, missing icons, covered panels and unusual UI layouts can still cause misses or mistakes. Prices fluctuate and a listed unique may have a restricted drop source. A reference alone does not establish Ritual availability or sale value.

## Shortcuts

| Key | Action |
| --- | --- |
| Ctrl+F | Scan the visible primary display once while the focused game fills it. Label recognized inventory, stash and reward items. |
| Ctrl+Shift+F | Scan only the game window once. Some graphics configurations return a blank frame. |
| Ctrl+G | Compare hovered gear, including uniques, with the linked build. Replaces the clipboard. |
| Ctrl+E | Price currency, stacks and uniques. Normal, magic and rare gear go to the guide. Replaces the clipboard. |
| F3 | Link a build or edit shortcuts. Keys also reach the game and may conflict with other tools. |
| F4 | See exchange rates and stacks to consider selling for chaos. |
| F6 / F7 / F8 / F9 / F10 | Currency, Expedition, Ritual, Abyss and Breach panels. |
| F11 / Shift+F11 | View loot statistics or begin the next map. |
| Ctrl+Shift+R | Reload prices from disk. |
| Esc or click in game | Clear scan labels. |

Upgrading from the original defaults swaps the two scan shortcuts at startup. Custom and disabled scan bindings stay in place. Use **F3** to check or change either shortcut. PoE2 also receives the keys, so Ctrl+F can focus stash search.

Keep the tooltip visible for up to a second after pressing **Ctrl+E** or **Ctrl+G**. Exalted sends one copy request and waits up to 800 ms for new clipboard data while PoE2 stays focused. It rejects copies owned by other apps. When Windows reports no owner, Exalted waits for the new clipboard sequence to stay stable across two polls, checks a short prefix, then accepts only text with an English item header and section separator.

Windows cannot verify the source of an ownerless copy. To require a click before reading one, set `"confirm_unowned_copy": true` in `%LOCALAPPDATA%\Exalted\config.json` and restart. **Paste copied item** only accepts the pending copy if the clipboard is still unchanged.

Successful stack checks add the priced stack to the loot session. Checking the same stack twice counts it twice. Gear comparisons and scans leave loot totals alone. Reset the session from F11 when starting a new run.

## Gear and Crafting Guide

1. On Mobalytics, select the PoE 2 build stage you want and copy its public build URL. The link in the empty editor is an example for Ulfhednar’s **ORO ENDGAME** variant.
2. In game, press **F3 → Link build**, paste the URL and choose **Import build**. Check the variant and target count. The last successful import stays on disk. Use **Change build** or reimport the same link to refresh it. Startup market sync leaves your guide alone.
3. Hover an identified piece and press **Ctrl+G**. Green means better, red means worse, amber means missing and blue marks extra mods. Equal rolls are neutral. For duplicate slots, Exalted prefers the same name or base, then the highest score. Use **Next slot** to cycle through the alternatives.
4. **Find on trade** opens the selected guide item's Mobalytics search in your browser. Check the league on the trade site. If the guide lacks a supported trade URL, **Open build** returns to Mobalytics.

**Build** measures explicit modifier match. Each target has equal weight. A roll of 80 against 100 earns 80% of that mod's points. Matching or beating a roll earns full points, and a missing mod earns zero. Added damage uses the midpoint. Some penalties and time intervals favor lower values. Extra mods add no points. **Largest gap** identifies the lowest-scoring target to consider when crafting or shopping.

Build excludes implicits, sockets, base defences, DPS and build interactions. It cannot establish whether a craft is possible or whether a different unique can replace a required one. Unusual wording, mixed effects, split lines and unrecognized penalties can produce misleading matches. Check the actual rolls before spending currency. Item classes and English text must match. Builds without explicit rolls can still provide a trade link.

**General** is a local estimate of roll quality and crafting potential. Hover normal, magic or rare equipment and press **Ctrl+E** or **Ctrl+G**. Select **Score details** for a breakdown. Gear outside the build can open directly to this view. A blank Build score means there is no matching target. Ctrl+E keeps its unique and currency price checks.

- A strong magic base can score highly before the item is finished. General weighs the average and strongest rolled affixes, then rewards useful combinations on separate affixes, the number of strong rolls and room to craft at the item's level. A two-line hybrid counts once. Locked items get no room-to-craft credit. An empty normal base gets a provisional level-only grade capped at 50.
- Tier comes from advanced item text when present. **~T** marks an inference from a unique match in the bundled tier tables. Missing tiers reduce confidence. A dash means there is insufficient information. Open slots refer to eventual rare capacity.
- Utility weights and combinations such as flat and increased Armour or physical damage and attack speed are heuristics. The score does not measure market demand, completed sales, expected profit, base-specific implicits or actual DPS. Compare similar listings with material and retry costs before investing.

### Improve gear

1. Hover normal, magic or rare gear and press **Ctrl+E** or **Ctrl+G**. Choose **Improve**. Use **My build** for the selected Mobalytics slot or **General** for a single improvement based on the current item. General works even when no guide matches. For builds saved before v0.3.0, reimport once to pick up defence types and special modifier tags.
2. Start on **Next**. In My build, **Steps** shows a longer conditional route when available. **Fresh base** previews a new normal item of the guide's type. It never changes the hovered item. The level shown is the minimum for the modeled effects, subject to the base's own availability.
3. Check **Mods** before spending. Keep matching or stronger rolls. Upgrade a weak tier or consider rerolling values inside a matching tier. Extra rolls can be useful. A hybrid occupies one slot even when it supplies two stats. Guide tags describe the original item's history. The route aims for the effects, which may be obtainable in more than one way.
4. Check **Materials** for quantities, unit prices and subtotals. The next step and single-pass estimate use league exchange rates in Exalted Orbs. The total assumes each listed step succeeds once. Buying the base, retries and alternatives cost extra. A missing quote leaves the estimate incomplete. A route that stops at a checkpoint only prices the listed steps.
5. Apply one step manually in game. Check the currency tooltip and eligible modifiers first. After a random roll, **Ctrl+E → Improve** again on the same slot. Stop on any unexpected outcome. Exalted has no crafting automation or item tracking between scans.

**Should I spend?** The banner on **Next** judges one attempt. Click **Limit** to change the default 5 ex per attempt for both modes until you close the app. Set 0 to avoid spending. The limit is advisory. It excludes buying a base and all later attempts. Use **Materials** for the full route.

- Green means the next addition looks worthwhile. General looks for strong rolls and synergy (score 70+). My build also checks for a matching roll and accepts a score of 60+ with a match. A strong magic base can qualify before becoming rare.
- Red means keep the item unchanged. A weak base, a risky removal or an excessive cost can outweigh a good score.
- Gold means check the details. A normal base or middling gear may merit one test up to 1 ex. Missing, hour-old or incomplete information cannot earn a green verdict.
- Full body armour repairs are always risky. Even a targeted removal gets at most a caution. The planner checks for a score of 75+ in General, or 65+ with an existing guide match in My build. Selecting a method evaluates it individually. The verdict estimates crafting potential using material quotes. It has no resale data or guaranteed success rate.

**Leveling**. In My build, click **Set character level** to check the current item's level requirement. This optional value lasts until you exit. Enter 0 to clear it. Attributes and future level changes still need checking in game. **Adapt to iLvl** previews the best available lower tier for supported ordinary single-effect rolls. It keeps your original guide and trade link. For example, at iLvl 75 a body armour can aim for +200–224 Life while +226 requires iLvl 80. Special or unknown mod families may need a different base.

**Full body armour**. Select a method to see the materials, what could be lost and the manual steps. Known prices are sorted per attempt. A dash means a missing quote. A low price says nothing about the chance of hitting the target. Keeping your gear costs nothing. A Rib on a full item can remove an important roll. The Necromancy omen specifies only the side. Do not use a Rib with an existing desecrated modifier. Whittling is a conditional suggestion based on matching all six affix groups to known modifier levels. Check the levels manually and stop if ambiguous. The selected material's tooltip takes precedence. The information comes from the bundled class tables, [Forgemarks](https://poe2db.tw/us/Forgemarks), [Desecration](https://poe2db.tw/us/Desecrated_Modifiers) and [Chaos Orbs](https://poe2db.tw/us/Chaos_Orb).

General uses the item's own class, level, modifier families and open prefixes or suffixes. It prioritizes useful combinations such as physical damage and attack speed or Armour and Life. The listed range is an aim for random rolls. Ordinary compatible essences on magic items give the stated effect. With six affixes, General looks for one weak replaceable roll and checks restrictions. In Conquerors, a Forgemark can select the roll to give up on qualifying equipment. The replacement is random and permanently fractured. Skip the craft if a miss would ruin the item for you. General has no resale data and cannot guarantee a profit.

**Options** lists alternative crafts and their costs separately from the main route. If a magic item has one unwanted roll, Improve can suggest testing the other slot with an Augmentation. Rescan immediately before considering removal. A second roll can change which removal is safe. When ordinary rare additions can fill one side, Improve compares the cost of the required Omens and fills the cheaper side first. Missing quotes favor the order using fewer Omens.

For example, the ORO ENDGAME gloves require a combined Armour/Evasion prefix. A pure Armour base triggers a warning. **Fresh base** shows the route for Ornate Gauntlets. For unsupported ring rolls, **Preview attainable ring rolls** can show an explicitly adjusted target using normal ring tiers. This leaves the original guide and trade search unchanged.

The planner covers normal and magic upgrades, compatible essences, side-specific additions and removals, selected special essences, alloys, desecration, reforging and within-tier rerolls. It stops on unverified targets, locked items and risky removals. It does not model every league mechanic, catalyst, special base, crafting interaction or roll weight. Unique items get a replacement check. Flasks and charms get basic magic steps. A single-pass estimate cannot predict the cost of hitting several rare outcomes. Compare it with trade before investing.

The bundled English tier data in `craft_pools.csv` contains numeric ranges and normalized effect keys from [PoE2DB](https://poe2db.tw/us/Crafting) for Armour and Armour/Evasion gloves, Armour boots and body armour, rings, amulets and two-handed maces. It was checked on 2026-12-24. Other recognized classes can load a public modifier table on demand. See [glove tiers](https://poe2db.tw/us/Gloves_str_dex), [Forgemarks](https://poe2db.tw/us/Forgemarks), [orbs](https://brandon-van-zyl.github.io/poe2-crafting-guide/tools/orbs/), [omens](https://brandon-van-zyl.github.io/poe2-crafting-guide/tools/omens/), [essences](https://brandon-van-zyl.github.io/poe2-crafting-guide/tools/essences/) and [desecration](https://brandon-van-zyl.github.io/poe2-crafting-guide/tools/desecration/). Recheck rules after game patches.

## Privacy and limits

- The overlay checks the foreground window title and executable name, polls configured keys while the game is active, and processes captures in memory. Visible scan (Ctrl+F by default) can include notifications or other content visible over the game on the primary display. Window scan (Ctrl+Shift+F by default) reads only the game window. There is no automatic switch or second capture. It uses Windows OCR locally. It checks clipboard sequence and ownership before reading copied text. The clipboard may still be saved by Windows clipboard history.
- Settings, the imported guide, price snapshots, icons, recognition templates and loot history stay in `%LOCALAPPDATA%\Exalted`. Delete that directory to reset all local state, including loot. No administrator rights, session cookies, process memory reads, global keyboard hooks, telemetry or automatic code updates are required.
- Startup and manual sync send public HTTPS requests to `poe.ninja`, `assets.poe.ninja` and `web.poecdn.com`. **Sync.cmd** also requests the selected league’s public item list from `api.poe2scout.com`. Importing a guide requests its public page from `mobalytics.gg`. Services can see network metadata such as your IP address. Comparisons stay local. Trade searches use the guide’s filters. Exalted sends no screenshots or copied item text.
- Improve requests prices from `poe.ninja` by league and category. Quotes refresh on opening the planner after five minutes or the server's longer cache interval. Offline estimates show the age of cached prices. For missing tier tables, Improve requests a fixed item class page from `poe2db.tw` and caches the normalized table locally.
- Prices are indicative. Art shared by several items, stack digits, partial caches, custom layouts and scaling can cause missed or incorrect labels. Confirm valuable trades manually. A blank game capture is not retried against the desktop.
- This is an independent project. It has no endorsement from Grinding Gear Games. Review current game rules before use.

## Verification

After setup, run `.venv\Scripts\python.exe -B -X utf8 check.py` from the project directory. The offline suite covers layout geometry, recognition decisions, price conversion, cache behavior, loot totals, foreground guards, guide parsing, scoring, trade routing and the native Windows comparison panel. Network and game interactions are simulated. Live game capture, OCR accuracy and current market responses still need validation on a playing PC.

## Release checklist

1. Run `.venv\Scripts\python.exe bump_version.py X.Y.Z` with the next version. This renames the launcher and updates `VERSION` together. Increase the patch for fixes, minor for new features and major for breaking changes.
2. Add a dated entry at the top of `CHANGELOG.md` and run `.venv\Scripts\python.exe -B -X utf8 check.py`.
3. Push the tested changes together to `main`. A change to `VERSION` triggers **Publish Windows release**. It creates the version tag, release notes, SHA-256 checksum and Windows ZIP.
4. Verify the download on the Releases page. To retry a failed run, use **Actions → Publish Windows release → Run workflow** on `main`. Existing releases are left unchanged.

To preview the ZIP and notes locally, run `python scripts/release.py` from a Git clone. It packages the committed files from `HEAD` into `dist`.

Adapted from [Exalt Eye](https://github.com/exalteye-poe2/exalt-eye/tree/68f70ae8f8ca6503eed01d1a076ca5d7798b773d) under the [MIT license](LICENSE). The original copyright notice is preserved. This repository distributes source code and tests. Game assets and player screenshots are excluded.
