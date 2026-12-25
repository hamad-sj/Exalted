"""Startup and manual price and public icon synchronization. No game input."""
import argparse
import sys
import urllib.error
from urllib.parse import urlencode
import market
from app_version import TITLE
from item_icons import source_icons
from price_sources import EXCHANGE_CATEGORIES, UNIQUE_CATEGORIES, NinjaClient, TradeUnavailable
import ritual
import scout
from stash_scan import ensure_icons, StashScanUnavailable


def main(prices_only=False, icons_from=None, extra_uniques=False):
    print(TITLE, flush=True)
    market.CACHE.mkdir(exist_ok=True, parents=True)
    selected = market.league()
    count = 0
    for endpoint, cats in [("exchange/current/overview", EXCHANGE_CATEGORIES),
                            ("stash/current/item/overview", UNIQUE_CATEGORIES)]:
        for cat in cats:
            query = urlencode({"league": selected, "type": cat})
            url = market.PREFIX + endpoint + "?" + query
            try:
                market.update(url)
                count += 1
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    print("Rate limited. Try again later.", err.headers.get("Retry-After", ""))
                    return 1
                print(cat, "HTTP", err.code)
            except (OSError, ValueError, TypeError, AttributeError) as err:
                print(cat, type(err).__name__)
                if isinstance(err, urllib.error.URLError) and not count:
                    break
    print(f"{selected}: {count} categories ready. Existing data remains available.")
    if extra_uniques:
        try:
            print(f"PoE2 Scout: {scout.refresh(selected)} supplementary unique quotes available.")
        except (OSError, ValueError, TypeError, OverflowError) as err:
            print("Scout unavailable. Keeping existing prices.", type(err).__name__)
    if not count and not scout.read(selected)[1]:
        return 1
    try:
        prices = NinjaClient(selected).prices()
        print(f"Unique names: {prices.unique_count} from poe.ninja, {len(prices.scout_prices)} additional from Scout.")
        refs = ritual.watchlist(prices, save=True)
        print(f"Ritual: {len(refs)} unique references, {len(prices.categories.get('Ritual', []))} Ritual prices.")
        if not prices.ritual_at:
            print("No Ritual quotes available. Retry Sync.cmd later.")
    except (OSError, ValueError, TradeUnavailable) as err:
        print("Could not update Ritual references.", err)
    if not prices_only:
        def report(done, total, _):
            if total:
                print(f"\rIcons {done}/{total}", end="", flush=True)
        try:
            sources = source_icons(icons_from)
            if icons_from and not sources:
                print("No usable Exalt Eye manifest in that folder. Using public icons.")
            result = ensure_icons(selected, report, allow_download=True, sources=sources)
        except (OSError, StashScanUnavailable) as err:
            print("Icon sync failed.", err)
            return 1
        if result.get("incomplete"):
            print("Some icons were unavailable. Re-run Sync.cmd later to retry.")
        print("\nCached icons:", len(result["items"]))
        if len(result["items"]) < 100:
            print("Incomplete icon cache. Check connectivity and run Sync again.")
            return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra-uniques", action="store_true")
    parser.add_argument("--prices-only", action="store_true")
    parser.add_argument("--icons-from", help="Path to an Exalt Eye icons folder")
    sys.exit(main(**vars(parser.parse_args())))
