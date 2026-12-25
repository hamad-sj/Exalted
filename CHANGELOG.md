# Exalted changelog

## v0.8.3 (2026-12-25)

- Run **Sync.cmd** to check PoE2 Scout for unique names missing from poe.ninja. The console reports how many it adds. Press **Ctrl+Shift+R** to reload an open overlay.
- Runeshape labels now show the highest priced name and quote in each category, including categories below 1 div. Additional bases include Runic Fork, daggers, shortbows and greatbows.
- Ctrl+E labels supplementary estimates separately. These estimates never affect loot totals or Ritual pickup references.

## v0.8.2 (2026-12-25)

- Runeshape labels sit to the right of the reward names. Shorter price counts keep the list readable.
- The summary clears all six rows when switching between the armour and weapon lists. Press Ctrl+F again to compare the new choices.

## v0.8.1 (2026-12-25)

- Open Runeshape Combinations and press **Ctrl+F** to compare unique armour and weapon choices. Look beside the rows for stars and below the list for the reason.
- The comparison counts distinct unique names priced at 5+ div and 1+ div in your synced league. Median price breaks ties. These counts do not predict drop chances.
- Missing prices and ties are marked. Currency rewards keep their normal price labels.

## v0.8.0 (2026-12-25)

- Ctrl+F now reads the Ritual Favours grid directly. The hourglass and inventory cannot win the reward star.
- Omens use synced league prices and stack counts. Missing quotes prompt a sync.
- Valuable uniques get approximate Divine guide prices marked with ~. The league watchlist includes Mageblood and Headhunter in Conquerors and grows without a top-N cutoff. Check the item before spending tribute.

## v0.7.0 (2026-12-25)

- Improve gives a spending recommendation with a reason for the next attempt. Choosing a repair updates the verdict and price.
- The clickable per-attempt limit starts at 5 ex. Changes last until Exalted closes.
- A low price alone no longer turns a repair green. Missing or old quotes prompt a price check.

## v0.6.0 (2026-12-25)

- New panels open in the middle of the primary screen. The title still lets you drag them.
- Improve shows small cached material icons, per-attempt costs and separate repair instructions.
- Full rare body armour gets a choice of eligible methods. The planner checks the iLvl 64 cap, locked mods, existing desecration and the lowest modifier level before showing options.
- My build can preview accessible lower tiers for ordinary guide rolls. Set character level to check the equipment level separately. The saved build stays unchanged.

## v0.5.0 (2026-12-25)

- Improve now offers **My build** and **General**. General works without a linked build and selects a reachable upgrade from the hovered item's rolls, open slots and level.
- The compact **Next** tab shows the recommended action and its price. Longer build routes, other materials and alternatives stay on separate tabs.
- Full rares get a targeted repair check with warnings for permanent replacements. If a safe target cannot be identified, the planner can recommend keeping the item.
- Fixed Physical Thorns range labels and ambiguous hybrid affix counts on plain item copies.

## v0.4.0 (2026-12-25)

- Added separate Build and General scores on Ctrl+E and Ctrl+G for normal, magic and rare equipment. Ctrl+E still price-checks uniques and currency.
- General rates existing rolls, combinations and crafting potential independently of the linked build. Strong magic bases can score highly with a single modifier.
- Score details shows affix groups, tiers, individual strength and combinations. Improve calls out standout rolls before risky steps.

## v0.3.1 (2026-12-24)

- Improve now offers a single Augmentation test when a magic piece has one unwanted roll and an open slot for a target roll. It prices removal separately and checks for a keeper on the other side.
- For ordinary rare additions, compare the Omen cost of finishing prefixes or suffixes first. Once one side is full, skip unnecessary Omens.
- Moved optional crafts to **Options** and labeled implicit rolls separately in **Mods**.

## v0.3.0 (2026-12-24)

- Added **Improve** to Ctrl+G with ordered crafting steps, a fresh-base preview, a modifier checklist and a priced materials list.
- Read advanced prefix, suffix, hybrid, fractured and desecrated metadata. Check item level and base compatibility before recommending currency.
- Added league-specific poe.ninja quotes, cached fallback and separate costs for optional or risky paths.
- Imported build targets now retain base defences, item level and special modifier tags. Reimport an older saved guide for these details.

## v0.2.4 (2026-12-24)

- Ctrl+G and Ctrl+E now accept fresh, stable PoE2 item text automatically when Windows reports no clipboard owner. Set `confirm_unowned_copy` to `true` in config.json to restore the prompt.

## v0.2.3 (2026-12-24)

- Fixed unique items such as Chernobog's Pillar showing 0/100 when unpunctuated flavour text displaced their explicit modifiers.

## v0.2.2 (2026-12-24)

- The main launcher now includes the release number in its filename. Each version bump renames it automatically. Existing shortcuts to `exalt.cmd` continue to work.

## v0.2.1 (2026-12-24)

- Fixed extra rows for affix names, tiers and tags in advanced item copies. The guide keeps the actual rolls and separates implicit and socket bonuses.

## v0.2.0 (2026-12-24)

- Both launchers sync prices and icons before startup and continue with cached data if sync fails.
- Press **Ctrl+G** to compare equipment with a Mobalytics build. Use **F3 → Link build** to import or change the active variant.
- Compare explicit rolls, see the largest gap and a score out of 100, switch slots and open the selected item's trade search.
- **Ctrl+E** keeps cached prices for currency and uniques. Normal, magic and rare gear now open the guide. The local sales estimator was removed.
- The console and F3 settings show the version. Both launchers support `--version` without starting the overlay.

## v0.1.0 (2026-12-23)

Baseline assigned retroactively to commit `5c4306f`. The original launcher does not display a version.

- Manual price and icon sync, hover price checks, inventory and reward scans, exchange rates, loot tracking and configurable shortcuts.
- Rare and magic gear estimates from recent local sales.
