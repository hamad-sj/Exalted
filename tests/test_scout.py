import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import market
import overlay
import runeshape
import scout
import sync
from price_sources import NinjaClient, NinjaPrices


def feed():
    return [
        dict(apiId="divine", currentPrice=300),
        dict(name="Existing", type="Helmets", currentPrice=4000),
        dict(name="New", type="Two Hand Maces", currentPrice=420),
        dict(name="New", type="Two Hand Maces", currentPrice=600),
        dict(name="Bad", type="Wands", currentPrice=-1),
        dict(name="Impossible", type="Wands", currentPrice=float("nan")),
        dict(name="Zero", type="Wands", currentPrice=0),
    ]


def test_scout_manual_sync_cache_and_reload():
    league = market.DEFAULT_LEAGUE
    def request(url, **kwargs):
        market.validate(url)
        assert url == "https://api.poe2scout.com/poe2/Leagues/Conquerors%20of%20Wraeclast/Items"
        return json.dumps(feed()).encode(), {}
    def cache(url):
        if url.endswith("=UniqueArmours"):
            return {"lines": [dict(name="Existing", baseType="Iron Helm", primaryValue=.2)]}, 100
        raise OSError()
    with TemporaryDirectory() as tmp, patch.object(market, "CACHE", Path(tmp)), \
            patch.object(market, "cached", cache), patch.object(market, "request", side_effect=request) as get, \
            patch.object(market, "league", return_value=league), patch.object(market, "update"), \
            patch("builtins.print"), patch.object(scout.time, "time", return_value=5000):
        client = NinjaClient(league)
        assert sync.main(prices_only=True) == 0
        assert not client.prices().scout_prices
        get.assert_not_called()
        assert sync.main(prices_only=True, extra_uniques=True) == 0
        assert scout.refresh(league) == 2
        assert not scout.read("Standard")[1]
        prices = client.prices(force=True)
        assert prices.lookup("Existing") == .2 and prices.unique_count == 1
        assert prices.scout_prices == {"new": 1.4} and prices.lookup("New") is None
        specs, totals, _ = runeshape.recommend([(183, "Helmet"), (233, "Two Hand Mace")], prices, 1152)
        assert "New 1.4 div (Scout)" in specs[1][2] and "Scout" in totals[-1][2]
        get.assert_called_once()
        with patch.object(scout.time, "time", return_value=9000):
            get.side_effect = OSError()
            assert sync.main(prices_only=True, extra_uniques=True) == 0
            assert scout.read(league)[1]
        with patch.object(scout.time, "time", return_value=5000 + scout.MAX_AGE):
            assert not client.prices().scout_prices


def test_invalid_scout_data_and_league_are_rejected():
    for items in [feed()[1:], [], {}, [dict(apiId="divine", currentPrice=0), *feed()[1:]]]:
        try:
            scout.parse(items)
        except ValueError:
            continue
        assert False, "No quotes without Divine conversion"
    for league in ["..", "x/y", "x\ny", ""]:
        try:
            scout._url(league)
        except ValueError:
            continue
        assert False, "Invalid league"
    for url in [scout.PREFIX+"Test/Other", scout.PREFIX+"Test/Items?x=2",
                "https://example.org/poe2/Leagues/Test/Items"]:
        try:
            market.validate(url)
        except ValueError:
            continue
        assert False, "Only the public PoE2 items URL is allowed"


def test_scout_hover_estimate_excluded_from_loot():
    prices = NinjaPrices("Test", scout_prices={"new": 1.4})
    app = SimpleNamespace(ninja=Mock(), loot=Mock(), show=Mock(), cfg={"league":"Test"})
    app.ninja.prices.return_value = prices
    overlay.Overlay._finish_copy(app, "Item Class: Wands\nRarity: Unique\nNew\nRunic Fork\n--------\nItem Level: 76")
    assert "Scout" in app.show.call_args.args[1] and "1.4 div" in app.show.call_args.args[1]
    app.loot.add.assert_not_called()


def test_unusual_bases_and_lower_value_choices():
    for base, category in [("Runic Fork", "Wand"), ("Crone Knife", "Dagger"), ("Shortbow", "Bow"),
                           ("Greatbow", "Bow"), ("Trarthan Cannon", "Crossbow"),
                           ("Rotwood Oar", "Staff"), ("Quarterstaves", "Quarterstaff")]:
        assert runeshape.category(base) == category
    prices = NinjaPrices("Test", unique_quotes=[
        ("A", "Shortbow", .02), ("B", "Greatbow", .3), ("B", "Greatbow", 5),
        ("C", "Iron Helm", 1), ("D", "Runemastered Greatbow", 500)])
    specs, _, _ = runeshape.recommend([(183, "Bow"), (233, "Helmet")], prices, 1152)
    assert "2 priced" in specs[0][2] and "Top B 0.3 div" in specs[0][2]
    assert specs[1][2].startswith("★")
