"""Synthetic Favours panels. No player screenshots or network required."""
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw

import market
import overlay
import ritual
import stash_scan as scan
from price_sources import NinjaClient, NinjaPrices


OMEN = "Omen of Dextral Exaltation"


def panel(width=2048, height=1152):
    image = Image.new("RGB", (width, height), "#10070a")
    d = ImageDraw.Draw(image)
    center = round(width/2 - height*.3125)
    pitch = height*70.3125/1440
    top = round(.2475*height)
    d.rectangle((center-.1*height, .13*height, center+.1*height, .16*height), "#fad991")
    for i in range(13):
        x = round(center + (i-6)*pitch)
        d.line((x, top, x, round(top+10*pitch)), "#322b20", width=2)
    for i in range(11):
        y = round(top+i*pitch)
        d.line((center-6*pitch, y, center+6*pitch, y), "#322b20", width=2)
    return image


def icon(seed, width=56):
    rng = np.random.default_rng(seed)
    pixels = rng.integers(0, 250, (9, width//6, 3), dtype=np.uint8)
    return Image.fromarray(pixels).resize((width, 56))


def put(img, grid, x, y, art):
    l,t,w,h = ritual._rect(grid, x,y,art.width//56)
    img.paste(art.resize((w,h)),(l,t))


def test_title_alone_is_not_a_board_and_seams_align():
    for w,h in [(2048,1152),(2560,1440),(3440,1440),(1920,1080)]:
        img = panel(w,h)
        g = ritual.find_grid(img)
        assert g and abs(g[0]-(w/2-h*.3125-6*g[2])) < 3
        assert abs(g[1]-h*.2475) < 2
        img.paste("black", (0,h//5,w,h))
        assert ritual.find_grid(img) is None


def test_omen_read_from_price_cache_and_header_never_starred():
    img = panel()
    grid = ritual.find_grid(img)
    art = icon(2)
    put(img,grid,0,2,art)
    img.paste(art,(900,209))   # same image as the hourglass decoy above the grid
    meta = [{"category":"Ritual","w":1,"h":1}]*2
    templates = ([OMEN,"Omen of Light"], np.stack([scan._to_vector(x) for x in (art,icon(6))]),None,meta)
    url = market.PREFIX+"exchange/current/overview?league=Test&type=Ritual"
    payload = {"items":[{"id":"omen","name":OMEN}],"core":{"rates":{"exalted":200}},
               "lines":[{"id":"omen","primaryValue":.03}]}
    with tempfile.TemporaryDirectory() as folder, patch.object(market, "CACHE", Path(folder)), \
         patch.object(market,"request",return_value=(json.dumps(payload).encode(),{})) as request, \
         patch.object(scan, "ocr_stack_counts", return_value=[2]):
        market.update(url)
        prices = NinjaClient("Test").prices()
        slots = ritual.scan_board(img, grid, templates, prices)
        assert len(slots)==1 and slots[0]["name"]==OMEN and slots[0]["count"]==2
        specs, totals, _ = overlay.ritual_labels(grid,slots,prices,templates[0])
        assert specs[0][2]=="★ 12 ex" and abs(specs[0][1]-451)<3
        assert OMEN in totals[0][2]
        assert request.call_count==1


def test_watchlist_uncapped_league_safe_and_not_driven_by_expensive_variant():
    p = NinjaPrices("Test", categories={"UniqueArmours":[(f"Rare find {i}",7.2) for i in range(130)]
                                     +[("Shared",200),("Shared",.1),("Border",5)]})
    with tempfile.TemporaryDirectory() as folder, patch.object(market,"CACHE",Path(folder)):
        refs = ritual.watchlist(p,save=True)
        assert len(refs)==131 and "Shared" not in refs and refs["Border"]==5
        p.categories["UniqueArmours"]=[("Rare find 0",45),("Rare find 1",4.99)]
        refs = ritual.watchlist(p,save=True)
        assert refs["Rare find 0"]==7 and "Rare find 1" not in refs
        assert ritual.watchlist(NinjaPrices("Other"))=={}
        assert "Mageblood" in ritual.watchlist(NinjaPrices(market.DEFAULT_LEAGUE))


def test_valuable_belt_competes_with_cheap_belt_and_keeps_fixed_price():
    img = panel()
    grid = ritual.find_grid(img)
    names = ["Mageblood","Cheap belt","Headhunter"]
    arts = [icon(i,112) for i in range(3)]
    meta = [dict(w=2,h=1,category="UniqueAccessories",file=f"belt{i}.webp") for i in range(3)]
    for i,art in enumerate(arts):
        put(img,grid,2*i,3,art)
    p = NinjaPrices(market.DEFAULT_LEAGUE, categories={"UniqueAccessories":[
        ("Mageblood",450),("Headhunter",300),("Cheap belt",.001)]})
    def read(folder,file):
        return None, arts[int(file[4])].convert("RGBA")
    with tempfile.TemporaryDirectory() as folder, patch.object(market,"CACHE",Path(folder)), \
         patch.object(scan,"_UNIQUE_MATRIX_CACHE",{}),patch.object(scan,"_UNIQUE_VEC_CACHE",{}), \
         patch.object(scan,"_UNIQUE_VECS_LOADED",True),patch.object(market,"read_icon",side_effect=read):
        slots=ritual.scan_board(img,grid,(names,None,None,meta),p)
    assert [(s["name"],s["total"]) for s in slots]==[("Mageblood",400),("Headhunter",250)]
    labels=overlay.label_specs(slots,{},highlight_best=True)
    assert labels[0][2]=="★ ~400 div" and labels[1][2]=="~250 div"


def test_missing_or_stale_omen_prices_are_explicit():
    p=NinjaPrices("Test")
    slot=dict(name=OMEN, count=1, rect=(300,400,56,56), unit_value=None,total=0,unique=False)
    labels, notes, _=overlay.ritual_labels((300,280,56),[slot],p,[OMEN])
    assert labels[0][2]=="Sync" and "Sync.cmd" in notes[0][2]
    p.ritual_at=time.time()-7200
    slot.update(total=2,unit_value=2)
    labels,notes,_=overlay.ritual_labels((300,280,56),[slot],p,[OMEN])
    assert "old" in notes[1][2]


def test_ritual_wins_over_generic_inventory_and_stash():
    img=panel()
    app=SimpleNamespace(_ritual_worker=Mock(), show=Mock())
    with patch.object(overlay,"capture_screen",return_value=img):
        overlay.Overlay._smart_worker(app,visible=True)
    app._ritual_worker.assert_called_once()
    app.show.assert_not_called()


def test_synced_omen_new_art_and_price_refresh_before_weekly_cache_expires():
    import io
    from contextlib import redirect_stdout
    import sync
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        icons = root / "icons"
        data = io.BytesIO()
        icon(7).save(data, "PNG")
        pool = [{"id": str(i), "name": f"Orb {i}", "image": f"https://assets.poe.ninja/{i}.png"}
                for i in range(102)]
        def request(url, **kwargs):
            if kwargs.get("icon"):
                return data.getvalue(), {}
            cat = url.split("type=")[-1]
            if cat == "UniqueAccessories":
                return json.dumps({"lines":[{"name":"Mageblood","primaryValue":425,
                     "icon":"https://web.poecdn.com/test-belt.png"}]}).encode(), {}
            items = pool if cat == "Currency" else [dict(id="dex", name=OMEN,
                        image="https://assets.poe.ninja/omen.png")]
            return json.dumps({"items":items,"core":{"rates":{"exalted":250}},
                                "lines":[{"id":items[0]["id"],"primaryValue":.02}]}).encode(), {}
        exchange = ["Currency"]
        with patch.object(market,"CACHE",root/"market"), patch.object(market,"ICONS",icons), \
             patch.object(scan,"ICONS_DIR",icons), patch.object(scan,"MANIFEST_PATH",icons/"manifest.json"), \
             patch.object(sync,"EXCHANGE_CATEGORIES",exchange),patch.object(scan,"EXCHANGE_CATEGORIES",exchange), \
             patch.object(sync,"UNIQUE_CATEGORIES",["UniqueAccessories"]), \
             patch.object(scan,"UNIQUE_CATEGORIES",["UniqueAccessories"]), \
             patch.object(market,"league",return_value="Test"), \
             patch.object(market,"request",side_effect=request) as calls, redirect_stdout(io.StringIO()):
            assert sync.main()==0
            assert scan.ensure_icons("Test")["items"]["Mageblood"]["w"]==2
            exchange.append("Ritual")
            calls.reset_mock()
            assert sync.main()==0
            assert calls.call_count==2
            assert scan.ensure_icons("Test")["items"][OMEN]["category"]=="Ritual"
            prices=NinjaClient("Test").prices()
            assert prices.lookup(OMEN)==.02 and prices.ritual_at
            calls.reset_mock()
            with patch.object(market.time,"time",return_value=prices.ritual_at+301):
                assert sync.main(prices_only=True)==0
            assert calls.call_count==1 and calls.call_args.args[0].endswith("type=Ritual")


def test_ambiguous_omen_art_gets_no_price():
    img = panel()
    g = ritual.find_grid(img)
    art = icon(1)
    put(img,g,1,2,art)
    vec = scan._to_vector(art)
    hit = ritual.omen_match(img, ritual._rect(g,1,2),
                            [OMEN,"Omen of Light"], np.stack([vec,vec]), [0,1])
    assert hit is None
