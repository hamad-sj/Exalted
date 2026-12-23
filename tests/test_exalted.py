import json
import tempfile
from pathlib import Path
from types import SimpleNamespace as Box
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw
import game
import market
import overlay
import price_sources
import screen_scan
import stash_scan


def test_grid_at_native_pixel_size_and_downscaled_preview():
    for width, height in [(2560, 1440), (2048, 1152)]:
        scale = height / 1440
        for count in [12, 24]:
            im = Image.new("RGB", (width, height), "#050404")
            draw = ImageDraw.Draw(im)
            for i in range(count+1):
                x = round((21.5+844*i/count)*scale)
                y = round((167+844*i/count)*scale)
                draw.line((x, round(167*scale), x, round(1011*scale)), "#29251d")
                draw.line((round(21.5*scale), y, round(865.5*scale), y), "#29251d")
            slots = stash_scan.regular_stash_slots(im)
            assert len(slots) == count**2
            assert sum(s[2] for s in slots[:count]) == round(865.5*scale) - round(21.5*scale)
            assert slots[-1][1] + slots[-1][3] == round(1011*scale)


def test_inventory_only_has_no_stash():
    im = Image.new("RGB", (2560, 1440), "#141210")
    assert stash_scan.regular_stash_slots(im) == []


def test_no_capture_without_focus():
    with patch.object(game, "foreground", return_value=None), patch("PIL.ImageGrab.grab") as grab:
        try:
            screen_scan.capture_screen()
        except screen_scan.ScanUnavailable:
            pass
        else:
            raise AssertionError("Missing focus guard")
        grab.assert_not_called()


def test_single_window_capture_discards_on_focus_loss():
    def bounds(hwnd, rect):
        rect._obj.right = 2560
        rect._obj.bottom = 1440
        return True
    with patch.object(game, "u", Box(GetWindowRect=bounds), create=True), \
         patch.object(game, "foreground", side_effect=[22, None]), \
         patch("PIL.ImageGrab.grab", return_value=Box(size=(2560,1440))) as grab:
        try:
            game.grab()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Focus changed")
        grab.assert_called_once_with(window=22)


def test_clipboard_sequence_and_owner():
    for sequence, owner, accepted in [(5,1,False), (6,2,False), (6,1,True)]:
        root = Box(after=lambda ms, f: f(), clipboard_get=Mock(return_value="Item Class: Bows"))
        fake = Box(GetClipboardSequenceNumber=Mock(side_effect=[5,sequence]),
                   GetClipboardOwner=lambda:owner, keybd_event=Mock())
        answers = []
        with patch.object(game, "u", fake, create=True), patch.object(game, "down", return_value=True), \
             patch.object(game, "pid", lambda x:x), patch.object(game, "foreground", return_value=1):
            game.copy_item(root, answers.append)
        assert root.clipboard_get.call_count == int(accepted)
        assert bool(answers[0]) == accepted


def test_held_key_does_not_repeat():
    fired = []
    app = Box(hotkeys={"scan":"ctrl+f"}, _capture_key=None, _auto_hide_armed_at=None,
              root=Mock(), cfg={"hide_on_click":False},
              _action_handlers=lambda:{"scan":lambda:fired.append(1)})
    controls = game.Controls(app)
    with patch.object(game, "foreground", return_value=2):
        for keys in [set(), {17,70}, {17,70}, {17,70}, set(), {17,70}]:
            with patch.object(game, "down", lambda key:key in keys):
                controls.tick()
    assert len(fired) == 2


def test_icon_policy_and_redirects():
    for url in ["file:///tmp/x","http://assets.poe.ninja/a","https://web.poecdn.com@invalid.example/x",
                "https://assets.poe.ninja.example/a","https://127.0.0.1/item","https://web.poecdn.com:8888/x"]:
        try:
            market.validate(url, True)
        except ValueError:
            continue
        raise AssertionError(url)
    market.validate("https://web.poecdn.com/image/one.png", True)
    assert market.NoRedirect().redirect_request(None) is None


def test_local_cache_dedup_and_price_comparison():
    url = market.PREFIX+"exchange/current/overview?league=Test&type=Currency"
    payload = {"lines":[{"id":"exalted","primaryValue":0.005}],
               "items":[{"id":"exalted","name":"Exalted Orb"}],
               "core":{"rates":{"exalted":200}}}
    with tempfile.TemporaryDirectory() as tmp, patch.object(market, "CACHE", Path(tmp)), \
         patch.object(market, "request", return_value=(json.dumps(payload).encode(), {})) as request:
        market.update(url)
        market.update(url)
        prices = price_sources.NinjaClient("Test").prices()
        assert prices.lookup("Exalted Orb") == .005
        assert prices.rates["exalted"] == 200
        assert request.call_count == 1


def test_no_online_request_on_empty_cache():
    with tempfile.TemporaryDirectory() as tmp, patch.object(market, "CACHE", Path(tmp)), \
         patch.object(market, "request") as request:
        try:
            price_sources.NinjaClient("Test").prices()
        except price_sources.TradeUnavailable:
            pass
        else:
            raise AssertionError("Expected offline cache error")
        request.assert_not_called()


def test_best_pick_and_totals():
    entries = [{"rect":(100+i*90,200,70,70),"unit_value":v,"total":v}
               for i,v in enumerate((.3,1.3,.7))]
    labels = overlay.label_specs(entries, {"exalted":200,"chaos":20}, True)
    assert [s[2].startswith("★") for s in labels] == [False,True,False]
    totals = overlay.total_pill_specs([
        ("Stash", {"total_value":1.2}, (0,0), "stash"),
        ("Inventory", {"total_value":1}, (0,0), "gold")], (2560,1440), {})
    assert 420 < totals[0][0] < 460 and 1011 < totals[0][1] < 1100
    assert 2000 < totals[1][0] < 2200 and 1150 < totals[1][1] < 1200


def test_local_loot():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "loot.json"
        tracker = overlay.LootTracker(p)
        tracker.add("Divine Orb", 2)
        tracker.new_map()
        assert overlay.LootTracker(p).total_divine == 2
        tracker.reset()
        assert overlay.LootTracker(p).total_divine == 0


def test_end_to_end_sync_then_offline_check():
    import io
    import sync
    from contextlib import redirect_stdout
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        icon = io.BytesIO()
        Image.new("RGB", (32,32), "gold").save(icon, "PNG")
        entries = [{"id": str(i), "name": f"Orb {i}",
                    "image": f"https://assets.poe.ninja/{i}.png"} for i in range(101)]
        payload = {"items": entries, "core":{"rates":{"exalted":200}},
                   "lines":[{"id":"0", "primaryValue":.5}]}
        def response(url, icon=False, **kwargs):
            return (picture if icon else json.dumps(payload).encode()), {}
        picture = icon.getvalue()
        with patch.object(market,"request",side_effect=response) as get, \
             patch.object(market,"league",return_value="Test"), \
             patch.object(market,"CACHE",base/"market"), \
             patch.object(market,"ICONS",base/"icons"), \
             patch.object(stash_scan,"ICONS_DIR",base/"icons"), \
             patch.object(stash_scan,"MANIFEST_PATH",base/"icons"/"manifest.json"), \
             patch.object(stash_scan,"EXCHANGE_CATEGORIES",["Currency"]), \
             patch.object(stash_scan,"UNIQUE_CATEGORIES",[]), \
             patch.object(sync,"EXCHANGE_CATEGORIES",["Currency"]), \
             patch.object(sync,"UNIQUE_CATEGORIES",[]), redirect_stdout(io.StringIO()):
            assert sync.main() == 0
            assert get.call_count == 102
            get.reset_mock()
            assert len(stash_scan.ensure_icons("Test")["items"]) == 101
            app = Box(ninja=price_sources.NinjaClient("Test"), loot=Mock(),
                      show=Mock(), cfg={"league":"Test"})
            overlay.Overlay._finish_copy(app, "Item Class: Currency\nRarity: Currency\nOrb 0\n--------\nStack Size: 3/10")
            app.loot.add.assert_called_once_with("Orb 0",1.5)
            assert "1.5 div" in app.show.call_args.args[1]
            get.assert_not_called()


def test_smart_scan_routes_quad_without_recapturing():
    import io
    from contextlib import redirect_stdout
    img = Image.new("RGB", (2560,1440))
    slots = [(20,170,35,35)] * 576
    app = Box(ninja=Mock(), _left_panel_printed_matches=Mock(return_value=[]),
              _stash_worker=Mock(), _scan_worker=Mock(), show=Mock())
    with patch.object(overlay,"capture_screen",return_value=img) as grab, \
         patch.object(overlay,"detect_slots",return_value=[]), \
         patch.object(overlay,"detect_inventory_slots",return_value=[1]), \
         patch.object(stash_scan,"regular_stash_slots",return_value=slots), \
         redirect_stdout(io.StringIO()):
        overlay.Overlay._smart_worker(app)
    app._stash_worker.assert_called_once_with(img, slots)
    app._scan_worker.assert_not_called()
    app.show.assert_not_called()
    grab.assert_called_once()
    assert not app._scanning and not app._stash_scanning
