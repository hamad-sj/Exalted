import json
import tempfile
from pathlib import Path
from types import SimpleNamespace as Box
from unittest.mock import Mock, call, patch

from PIL import Image, ImageDraw
import game
import market
import overlay
import price_sources
import screen_scan
import stash_scan


def test_panel_sizes_and_position_at_175_percent():
    assert overlay.panel_text_pixels(1440, 168) == 24
    assert overlay.panel_text_pixels(1080, 168) == 18
    assert overlay.panel_position(2510, 1400, 951, 1369, 2560, 1440) == (1601, 63)
    assert overlay.panel_position(-10, -10, 951, 1369, 2560, 1440) == (0, 0)


def test_grid_text_keeps_price_precision_and_reward_star():
    large = Box(measure=lambda text: 10 * len(text))
    small = Box(measure=lambda text: 6 * len(text))
    fonts = [large, small]
    assert overlay.grid_price_text("14 ex", 60, fonts) == ("14 ex", large)
    assert overlay.grid_price_text("1.8 chaos", 60, fonts) == ("1.8c", large)
    assert overlay.grid_price_text("0.18 ex", 30, fonts) == ("0.18e", small)
    assert overlay.grid_price_text("<0.01 ex", 30, fonts) == ("<.01e", small)
    assert overlay.grid_price_text("★ 1.15 div", 58, fonts) == ("★ 1.15d", small)


def test_larger_totals_clear_the_grid_and_keep_inventory_gold_alignment():
    result = {"total_value": .5}
    stash, inventory = overlay.total_pill_specs([
        ("Stash", result, (0, 0), "stash"),
        ("Inventory", result, (0, 0), "gold")], (2560, 1440), {"chaos": 26})
    assert stash[1] - 45 >= 1011
    assert inventory[1] == 1176.5 and inventory[3] == (21, 39)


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


def test_exchange_one_div_filters_before_limit_and_never_rounds_up():
    currency = [(f"Expensive {i}", 10-i) for i in range(7)]
    currency += [("Orb of Extraction", 1.63), ("Architect's Orb", 1.18),
                 ("Divine Orb", 1), ("Exact", 1), ("Core Destabiliser", .664),
                 ("Crystallised Corruption", .5137), ("Quarter", .25),
                 ("Orb", .1), ("Invalid", 0)]
    prices = price_sources.NinjaPrices("Test", rates={"chaos": 26.62, "exalted": 304.3},
                                      categories={"Currency": currency})
    icons = {}
    lines = overlay.exchange_lines(prices, icons=icons)
    first = next(i for i, line in enumerate(lines) if "What 1 div buys" in line) + 1
    stop = lines.index("", first)
    assert [icons[i] for i in range(first, stop)] == [
        "Exact", "Core Destabiliser", "Crystallised Corruption", "Quarter", "Orb"]
    for i, qty in zip(range(first, stop), [1, 1, 1, 4, 10]):
        assert f" x{qty} " in lines[i]
    assert any(line.startswith("Orb of Extraction") for line in lines[stop:])
    assert all(lines[i].startswith(name) for i, name in icons.items())


def test_exchange_explains_empty_one_div_section():
    prices = price_sources.NinjaPrices("Test", rates={"chaos": 25, "exalted": 300},
                                      categories={"Currency": [("Mirror", 2000), ("Divine Orb", 1)]})
    lines = overlay.exchange_lines(prices)
    assert any("No affordable" in line for line in lines)
    assert not any(" x0 " in line for line in lines)


def test_exchange_uses_unrounded_rates_and_skips_missing_conversions():
    prices = price_sources.NinjaPrices("Test", rates={"chaos": 26.62, "exalted": 304.3})
    lines = overlay.exchange_lines(prices)
    assert "26.62 chaos" in lines[0] and "304.3 ex" in lines[0] and "11.43 ex" in lines[0]
    assert "266.2 chaos" in lines[1] and "3043 ex" in lines[1] and "3.76 div" in lines[1]
    del prices.rates["chaos"]
    assert "unavailable" in overlay.exchange_lines(prices)[0]


def test_inventory_only_has_no_stash():
    im = Image.new("RGB", (2560, 1440), "#141210")
    assert stash_scan.regular_stash_slots(im) == []


def _hideout_inventory(width=2560, height=1440):
    scale = height / 1440
    img = Image.new("RGB", (width, height), "#72543c")
    draw = ImageDraw.Draw(img)
    for x in (100, 490, 610, 1020):
        draw.rectangle((round(x*scale), 0, round((x+75)*scale), height), "#352216")
    # A full-height dark equipment panel must not count as a second window.
    draw.rectangle((width-round(880*scale), 0, width, height), "#080604")
    left = width - 867*scale
    for i in range(13):
        x = round(left + 70.5*i*scale)
        draw.line((x, round(786*scale), x, round(1139*scale)), "#554938", width=2)
    for j in range(6):
        y = round((786+70.5*j)*scale)
        draw.line((round(left), y, width-round(21*scale), y), "#554938", width=2)
    return img


def test_hideout_columns_never_trigger_reward_or_stash_retries():
    img = _hideout_inventory()
    assert len(stash_scan.detect_inventory_slots(img)) == 60
    for x, priced in [(500, 3), (20, 0), (500, 0)]:
        phantom = [(x, y, 70, 70) for y in (200, 280, 360)]
        app = Box(ninja=Mock(), _left_panel_printed_matches=Mock(return_value=[]),
                  _stash_worker=Mock(return_value=priced), _scan_worker=Mock(return_value=2),
                  show=Mock())
        with patch.object(overlay, "capture_screen", return_value=img) as grab, \
             patch.object(overlay, "detect_slots", side_effect=lambda im, *a: [] if a else phantom):
            overlay.Overlay._smart_worker(app, visible=True)
        app.show.assert_not_called()
        app._scan_worker.assert_not_called()
        app._stash_worker.assert_called_once_with(img, [], inventory_only=True)
        grab.assert_called_once_with(visible=True)


def test_inset_reward_panel_with_inventory_still_runs_reward_scan():
    img = _hideout_inventory(2048, 1152)
    draw = ImageDraw.Draw(img)
    draw.rectangle((200, 215, 875, 790), "#050404")
    slots = [(240, y, 56, 56) for y in (285, 341, 397)]
    for x, y, w, h in slots:
        draw.rectangle((x, y, x+w, y+h), "#08062b", outline="#493f30")
    app = Box(ninja=Mock(), _left_panel_printed_matches=Mock(return_value=[]),
              _stash_worker=Mock(), _scan_worker=Mock(return_value=3), show=Mock())
    with patch.object(overlay, "capture_screen", return_value=img), \
         patch.object(overlay, "detect_slots", side_effect=lambda im, *a: [] if a else slots):
        overlay.Overlay._smart_worker(app, visible=True)
    app.show.assert_not_called()
    app._scan_worker.assert_called_once_with(img, report_empty=False, ocr_matches=None)
    app._stash_worker.assert_not_called()


def test_fixed_grid_recovers_diagonal_weapon_and_top_row_currency():
    # A diagonal weapon leaves its top-left cell plain red. The top
    # currency is at y=167, inside the special-tab header exclusion.
    img = Image.new("RGB", (2560, 1440), "#060505")
    grid = [(22+70*x, 167+70*y, 70, 70) for y in range(12) for x in range(12)]
    sword = Image.new("RGBA", (140, 210), (42, 3, 3, 255))
    ImageDraw.Draw(sword).line((13, 193, 126, 15), fill="#ddd8ce", width=17)
    assert not stash_scan._cell_occupied(sword.crop((0, 0, 70, 70)).convert("RGB"))
    orb = Image.new("RGBA", (70, 70), "#050529")
    ImageDraw.Draw(orb).ellipse((10, 10, 60, 60), fill="#ead095")
    icons = {"sword": sword, "orb": orb}
    manifest = {"items": {
        "Sword": dict(file="sword", w=2, h=3, category="UniqueWeapons"),
        "Orb": dict(file="orb", w=1, h=1, category="Currency"),
    }}
    img.paste(orb, grid[3][:2])
    img.paste(sword, grid[50][:2])
    with patch.object(market, "read_icon", side_effect=lambda path, name: (None, icons[name])), \
         patch.object(stash_scan, "_load_unique_vecs_disk"), \
         patch.object(stash_scan, "_UNIQUE_MATRIX_CACHE", {}), \
         patch.object(stash_scan, "_UNIQUE_VEC_CACHE", {}), \
         patch.object(stash_scan, "_UNIQUE24_CACHE", {}):
        names, matrix, coarse, metas = stash_scan.build_templates(manifest)
        def scan(rects):
            result = stash_scan.scan_slots(img, rects, names, matrix, lambda _: 1,
                                           ocr_counts=False, coarse=coarse, template_meta=metas)
            return [(s["name"], s["rect"][:2]) for s in result["slots"]]
        assert scan(grid) == [("Orb", grid[3][:2]), ("Sword", grid[50][:2])]
        assert scan([grid[3]]) == []
        assert not stash_scan._fixed_grid_columns(grid[:-1] + [grid[0]])
    stash_scan.release_frames()


def test_dark_special_tab_and_printed_rewards_survive_inventory_check():
    img = _hideout_inventory()
    assert not stash_scan.has_left_panel(img)
    matches = [{"rect": (200, y, 300, 32)} for y in (240, 310, 380)]
    app = Box(ninja=Mock(), _left_panel_printed_matches=Mock(return_value=matches),
              _stash_worker=Mock(), _scan_worker=Mock(return_value=3), show=Mock())
    with patch.object(overlay, "capture_screen", return_value=img), \
         patch.object(overlay, "detect_slots", return_value=[]):
        overlay.Overlay._smart_worker(app, visible=True)
    app.show.assert_not_called()
    app._scan_worker.assert_called_once_with(img, report_empty=False, ocr_matches=matches)
    app._stash_worker.assert_not_called()
    img.paste((38, 34, 32), (20, 160, 865, 1010))
    assert stash_scan.has_left_panel(img)


def test_fallback_sees_first_two_inventory_columns_at_16_9():
    for width, height in [(2560, 1440), (2048, 1152), (1920, 1080)]:
        scale = height / 1440
        im = Image.new("RGB", (width, height), "#131311")
        draw = ImageDraw.Draw(im)
        for x, y in [(1697, 790), (1768, 932)]:
            draw.rectangle(tuple(round(i * scale) for i in (x, y, x+66, y+66)),
                           fill="#040628")
        slots = stash_scan.detect_slots(im, stash_scan.INVENTORY_REGION,
                                        stash_scan.INVENTORY_GEOMETRY)
        assert len(slots) == 2 and overlay.inventory_slots_aligned(slots,width,height) == 2
        stash_scan.release_frames()


def test_lone_inventory_match_survives_empty_fallback():
    result = {"occupied_cells":1, "matches":[{"name":"Exalted Orb"}]}
    with patch.object(stash_scan,"detect_inventory_slots",return_value=[(1693,786,70,70)]), \
         patch.object(stash_scan,"scan_slots",return_value=result), \
         patch.object(stash_scan,"detect_slots",return_value=[]) as fallback:
        assert stash_scan.scan_inventory(Mock(),[],None,None) is result
        fallback.assert_not_called()


def test_retry_keeps_first_inventory_column_at_1440p():
    label = (1763,856,"1 ex","#ffffff")
    first = ([label], [], [], "Inventory", "")
    retry = ([], [], [], "Rewards", "")
    assert overlay.merge_retry_label_results(first,retry,2560,1440)[0] == [label]


def test_blank_capture_reports_capture_error_without_second_read():
    def bounds(hwnd, rect):
        rect._obj.right = 2560
        rect._obj.bottom = 1440
        return True
    with patch.object(game, "u", Box(GetWindowRect=bounds), create=True), \
         patch.object(game, "foreground", return_value=22), \
         patch("PIL.ImageGrab.grab", return_value=Image.new("RGB",(2560,1440))) as grab:
        try:
            screen_scan.capture_screen()
        except screen_scan.ScanUnavailable as exc:
            assert "blank image" in str(exc)
        else:
            raise AssertionError("Blank capture was treated as an empty inventory")
        grab.assert_called_once_with(window=22)


def test_blank_window_suggests_only_the_bound_visible_shortcut():
    for visible, shortcut, expected in [
        (False, "ctrl+f", "Ctrl+F"),
        (False, "alt+g", "Alt+G"),
        (False, "", None),
        (True, "alt+g", None),
    ]:
        app = Box(hotkeys={"hotkey_visible_scan": shortcut}, show=Mock())
        with patch.object(game, "grab", side_effect=game.BlankFrameError("blank image")) as grab:
            overlay.Overlay._smart_worker(app, visible=visible)
        grab.assert_called_once_with(visible=visible)
        title, message = app.show.call_args.args
        assert title == "Smart scan unavailable"
        if expected:
            assert expected in message and "primary display" in message
        else:
            assert message == "blank image"


def test_visible_capture_requires_primary_fullscreen_and_stable_focus():
    for width, focus, expected_reads, success in [
        (1920, [22], 0, False),
        (2560, [22, None], 0, False),
        (2560, [22, 22, None], 1, False),
        (2560, [22, 22, 22], 1, True),
    ]:
        def bounds(hwnd, rect):
            rect._obj.right = width
            rect._obj.bottom = 1440
            return True
        api = Box(GetWindowRect=bounds, GetSystemMetrics=lambda n: (2560,1440)[n])
        frame = Image.new("RGB", (2560,1440))
        frame.putpixel((100,100), (220,220,220))
        with patch.object(game, "u", api, create=True), \
             patch.object(game, "foreground", side_effect=focus), \
             patch("PIL.ImageGrab.grab", return_value=frame) as grab:
            try:
                captured, origin = game.grab(visible=True)
            except RuntimeError:
                assert not success
            else:
                assert success and captured is frame and origin == (0,0)
            assert grab.call_count == expected_reads
            if expected_reads:
                grab.assert_called_once_with(bbox=(0,0,2560,1440), all_screens=False,
                                             include_layered_windows=False)


def test_stack_recovery_discards_off_baseline_icon_highlight():
    # Two faint glyphs followed by a bright patch on the icon.
    im = Image.new("RGB", (70,70))
    draw = ImageDraw.Draw(im)
    for x, y, value in [(4,7,135), (14,7,210), (26,2,230)]:
        draw.rectangle((x,y,x+6,y+12), outline=(value,)*3, width=2)
    assert len(stash_scan._digit_scores(im, recover=True)) == 2
    # Reject a possible missing middle digit instead of joining across it.
    draw.rectangle((13,5,22,22), fill="black")
    assert stash_scan._digit_scores(im, recover=True) is None


def test_ocr_context_does_not_replace_a_known_stack():
    cells = [Image.new("RGB", (70,70)) for _ in range(2)]
    def boxes(sheet):
        w = sheet.width // stash_scan.COUNT_SHEET_COLS
        return [("99",25,25,20,30), ("9",w+25,25,15,30)]
    with patch.object(stash_scan, "read_stack_count", side_effect=[20,None]):
        assert stash_scan.ocr_stack_counts(cells, ocr_boxes_fn=boxes) == [20,9]


def test_sparse_inventory_after_empty_reward_uses_one_capture():
    img = Image.new("RGB", (2560,1440))
    app = Box(ninja=Mock(), _left_panel_printed_matches=Mock(return_value=[]),
              _stash_worker=Mock(return_value=1), _scan_worker=Mock(return_value=0), show=Mock())
    with patch.object(overlay,"capture_screen",return_value=img) as grab, \
         patch.object(overlay,"detect_slots",side_effect=lambda im,*a: [(2046,1068,70,70)] if a else []), \
         patch.object(overlay,"detect_inventory_slots",return_value=[]):
        overlay.Overlay._smart_worker(app, visible=True)
    app._stash_worker.assert_called_once_with(img, [], report_empty=False,
                                              inventory_only=True, require_price=True)
    app._scan_worker.assert_called_once()
    app.show.assert_not_called()
    grab.assert_called_once_with(visible=True)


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


CHAOS_STACK = ("Item Class: Stackable Currency\r\nRarity: Currency\r\nChaos Orb\r\n"
               "--------\r\nStack Size: 13/20\r\n")


def _copy_trial(delay=0, owner=1, busy=0, held=True, lose_focus=False, sent=None,
                text=CHAOS_STACK, confirm=False, replace_at=None):
    clock = [0]
    def after(ms, callback):
        clock[0] += ms
        callback()
    api = Mock()

    def sequence():
        if replace_at is not None and clock[0] >= replace_at:
            return 7
        return 5 if clock[0] < delay else 6

    api.GetClipboardSequenceNumber.side_effect = sequence
    api.GetClipboardOwner.return_value = owner
    api.OpenClipboard.side_effect = lambda _: clock[0] >= busy
    api.MapVirtualKeyW.side_effect = lambda vk, _: {17: 29, 67: 46}[vk]
    api.SendInput.side_effect = lambda n, buf, size: n if sent is None else sent
    done = Mock()
    with patch.object(game, "u", api, create=True), patch.object(game, "down", return_value=held), \
         patch.object(game, "pid", lambda x: x or 0), \
         patch.object(game, "foreground", lambda: None if lose_focus and clock[0] else 1), \
         patch.object(game.time, "monotonic", lambda: clock[0]/1000), \
         patch.object(game, "_clipboard_text", return_value=text) as read:
        game.copy_item(Box(after=after), done, confirm_unowned=confirm)
    done.assert_called_once()
    api.SendInput.assert_called_once()
    return api, read, done.call_args.args


def test_clipboard_sequence_and_owner():
    for opts, reason in [({"delay": 5000}, "unchanged"), ({"owner": 2}, "foreign"),
                         ({"owner": None, "confirm": True}, "unowned"), ({"busy": 5000}, "busy"),
                         ({"lose_focus": True}, "focus"), ({"sent": 0}, "blocked")]:
        _, read, result = _copy_trial(**{"delay": 40, **opts})
        read.assert_not_called()
        assert result[:2] == ("", reason)


def test_fresh_ownerless_gear_and_currency_skip_confirmation():
    gear = ("Item Class: Tower Shields\nRarity: Unique\nChernobog's Pillar\n"
            "Blacksteel Tower Shield\n--------\nItem Level: 80\n--------\n+41% to Fire Resistance")
    for text in (CHAOS_STACK, gear, "\ufeff" + gear):
        api, read, result = _copy_trial(delay=50, owner=None, busy=110, text=text)
        assert result == (text,)
        read.assert_called_once()
        api.CloseClipboard.assert_called_once()


def test_ownerless_clipboard_rejects_nonitems_and_incomplete_headers():
    for text in ("unrelated text", "other\n" + CHAOS_STACK, "Item Class: Ring",
                 CHAOS_STACK.replace("Chaos Orb", ""), CHAOS_STACK.replace("--------", ""),
                 CHAOS_STACK.replace("Currency\r\nChaos", "Invalid\r\nChaos")):
        _, read, result = _copy_trial(delay=40, owner=None, text=text)
        read.assert_called_once()
        assert result == ("", "format")


def test_changed_or_stale_ownerless_copy_is_never_read():
    for opts in ({"delay": 5000}, {"delay": 40, "replace_at": 75},
                 {"delay": 40, "lose_focus": True}, {"delay": 40, "busy": 1000}):
        _, read, result = _copy_trial(owner=None, **opts)
        read.assert_not_called()
        assert result[0] == "" and result[1] in ("unchanged", "changed", "focus", "busy")


def test_ownerless_read_rechecks_owner_focus_and_sequence_under_lock():
    for source in ("owner", "focus", "sequence", "pid"):
        api = Mock()
        api.GetClipboardOwner.side_effect = [None, 99 if source == "owner" else None]
        api.GetClipboardSequenceNumber.side_effect = [6, 7 if source == "sequence" else 6]
        with patch.object(game, "u", api, create=True), \
             patch.object(game, "foreground", side_effect=[1, None if source == "focus" else 1]), \
             patch.object(game, "pid", side_effect=[8, 9 if source == "pid" else 8]), \
             patch.object(game, "_clipboard_text", return_value=CHAOS_STACK):
            assert game._read_copy(6, 1, 8, allow_unowned=True)[0] == ""
            api.CloseClipboard.assert_called_once()


def test_late_clipboard_and_temporary_lock_only_copy_once():
    for held in (True, False):
        api, read, result = _copy_trial(delay=310, busy=430, held=held)
        read.assert_called_once()
        api.CloseClipboard.assert_called_once()
        assert result == (CHAOS_STACK,)
        n, events, size = api.SendInput.call_args.args
        keys = [(event.data.keyboard.vk, event.data.keyboard.flags) for event in events]
        assert keys == ([(67, 0), (67, 2)] if held else [(17, 0), (67, 0), (67, 2), (17, 2)])
        assert all(event.kind == 1 and event.data.keyboard.scan for event in events)
        assert n == len(keys)
        if game.sys.platform == "win32":
            assert size == (40 if game.ct.sizeof(game.ct.c_void_p) == 8 else 28)


def test_clipboard_lock_rechecks_sequence_and_source():
    api = Mock()
    api.OpenClipboard.return_value = True
    with patch.object(game, "u", api, create=True), patch.object(game, "own_window", return_value=True), \
         patch.object(game, "_clipboard_text", return_value=CHAOS_STACK) as read:
        api.GetClipboardSequenceNumber.return_value = 7
        assert game._read_copy(6, 1, 1) == ("", "changed")
        assert game.paste_unowned_item(6) == ""
        api.GetClipboardOwner.return_value = 2
        assert game.paste_unowned_item(7) == ""
        read.assert_not_called()
        api.GetClipboardOwner.return_value = None
        assert game.paste_unowned_item(7) == CHAOS_STACK
        read.assert_called_once()
        assert api.CloseClipboard.call_count == 4


def test_partial_chord_only_releases_inserted_keys():
    api = Mock()
    api.MapVirtualKeyW.return_value = 1
    for sent, released in [(1, [17]), (2, [67, 17]), (3, [17])]:
        api.SendInput.side_effect = [sent, len(released)]
        with patch.object(game, "u", api, create=True), patch.object(game, "down", return_value=False), \
             patch.object(game, "foreground", return_value=1):
            assert not game._send_copy(1)
        events = api.SendInput.call_args.args[1]
        assert [(e.data.keyboard.vk, e.data.keyboard.flags) for e in events] == [
            (key, 2) for key in released]


def test_bounded_unicode_clipboard_read():
    api, kernel = Mock(), Mock()
    with patch.object(game, "u", api, create=True), patch.object(game, "k", kernel, create=True):
        for value, expected in [(CHAOS_STACK + "\0padding", CHAOS_STACK), ("x"*65537 + "\0", ""),
                                ("no terminator", "")]:
            data = game.ct.create_string_buffer(value.encode("utf-16-le"))
            kernel.GlobalSize.return_value = game.ct.sizeof(data)
            kernel.GlobalLock.return_value = game.ct.addressof(data)
            assert game._clipboard_text() == expected
        assert kernel.GlobalUnlock.call_count == 3


def test_ownerless_unicode_read_stops_at_unrelated_prefix():
    api, kernel = Mock(), Mock()
    with patch.object(game, "u", api, create=True), patch.object(game, "k", kernel, create=True):
        for text in ("other text" * 100, CHAOS_STACK):
            data = game.ct.create_string_buffer((text + "\0").encode("utf-16-le"))
            kernel.GlobalSize.return_value = game.ct.sizeof(data)
            kernel.GlobalLock.return_value = game.ct.addressof(data)
            with patch.object(game.ct, "string_at", wraps=game.ct.string_at) as read:
                if text == CHAOS_STACK:
                    assert game._clipboard_text(item_only=True) == CHAOS_STACK
                else:
                    assert game._clipboard_text(item_only=True) == ""
                    read.assert_called_once_with(game.ct.addressof(data), 64)
    assert kernel.GlobalUnlock.call_count == 2


def test_price_hotkey_respects_confirmation_setting():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.cfg, app.root = dict(overlay.DEFAULT_CONFIG), Mock()
    with patch.object(game, "copy_item") as copy, patch.object(game, "foreground", return_value=1):
        for expected in (False, True):
            app._busy = False
            app.price_check()
            assert copy.call_args.kwargs["confirm_unowned"] is expected
            app.cfg["confirm_unowned_copy"] = True


def test_confirmed_item_paste_prices_13_chaos_once():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app._busy, app.show, app.ninja, app.loot = True, Mock(), Mock(), Mock()
    app.cfg = {"league": "Example"}
    prices = app.ninja.prices.return_value
    prices.rates = {"chaos": 25, "exalted": 300}
    prices.lookup.return_value = 1/25
    with patch.object(game, "paste_unowned_item", return_value=CHAOS_STACK) as paste:
        app._finish_copy("", "unowned", 6)
        paste.assert_not_called()
        app.loot.add.assert_not_called()
        click = app.show.call_args.kwargs["actions"][0][1]
        click()
        click()
        paste.assert_called_once_with(6)
    prices.lookup.assert_called_once_with("Chaos Orb")
    app.loot.add.assert_called_once_with("Chaos Orb", 13/25)
    assert "13 chaos" in app.show.call_args.args[1] and not app._busy


def test_failed_copy_explains_problem_without_displaying_clipboard_text():
    app = Box(_busy=True, show=Mock(), ninja=Mock(), loot=Mock())
    for reason in ("foreign", "busy", "blocked", "unchanged", "text", "format", ""):
        overlay.Overlay._finish_copy(app, "unrelated clipboard content", reason)
        assert "unrelated" not in str(app.show.call_args) and not app._busy
    app.loot.add.assert_not_called()
    app.ninja.prices.assert_not_called()


def test_scan_defaults_upgrade_and_custom_bindings_survive_restart():
    with tempfile.TemporaryDirectory() as tmp, patch.object(overlay, "APP_DIR", Path(tmp)), \
         patch.object(overlay, "CONFIG_PATH", Path(tmp) / "config.json") as path:
        def pair():
            keys, problems = overlay.sanitize_hotkeys(overlay.load_config())
            assert not problems, problems
            return keys["hotkey_visible_scan"], keys["hotkey_scan"]

        assert pair() == ("ctrl+f", "ctrl+shift+f")
        for stored, expected in [
            ({"hotkey_scan": "ctrl+f"}, ("ctrl+f", "ctrl+shift+f")),
            ({"hotkey_scan": "ctrl+f", "hotkey_visible_scan": "ctrl+shift+f"},
             ("ctrl+f", "ctrl+shift+f")),
            ({"hotkey_scan": "alt+g"}, ("ctrl+shift+f", "alt+g")),
            ({"hotkey_scan": "ctrl+shift+f"}, ("", "ctrl+shift+f")),
            ({"hotkey_scan": "ctrl+f", "hotkey_visible_scan": ""}, ("", "ctrl+f")),
            ({"hotkey_scan": "ctrl+f", "hotkey_exchange": "ctrl+shift+f"}, ("", "ctrl+f")),
        ]:
            path.write_text(json.dumps(stored), encoding="utf-8")
            assert pair() == expected
            assert json.loads(path.read_text(encoding="utf-8")) == stored

        # F3 can deliberately restore the old pair after the upgrade.
        keys = dict(overlay.HOTKEY_DEFAULTS, hotkey_scan="ctrl+f",
                    hotkey_visible_scan="ctrl+shift+f", hotkey_exchange="alt+g")
        overlay.save_hotkeys(keys)
        assert pair() == ("ctrl+shift+f", "ctrl+f")


def test_scan_shortcuts_dispatch_exactly_once_to_correct_capture_mode():
    app = overlay.Overlay.__new__(overlay.Overlay)
    app.cfg = dict(overlay.DEFAULT_CONFIG)
    app.hotkeys = overlay.HOTKEY_DEFAULTS
    app.root = Mock()
    app._capture_key = app._auto_hide_armed_at = None
    app.smart_scan = Mock()
    controls = game.Controls(app)
    with patch.object(game, "foreground", return_value=2):
        for keys in [set(), {17, 70}, set(), {17, 16, 70}, {17, 70}, set()]:
            with patch.object(game, "down", lambda key: key in keys):
                controls.tick()
    assert app.smart_scan.call_args_list == [call(visible=True), call()]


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


def test_inventory_scan_never_assigns_a_price_to_an_absent_stash():
    inventory = {"total_value": .4}
    for stash in (None, {"total_value": 0, "matches": []}):
        totals = overlay.total_pill_specs([
            ("Stash", stash, (0, 0), "stash"),
            ("Inventory", inventory, (0, 0), "gold")],
            (2560, 1440), {"chaos": 25, "exalted": 300})
        assert len(totals) == 1 and totals[0][2].startswith("Inventory: 10 chaos")


def test_tiny_positive_stash_total_survives_without_inventory():
    totals = overlay.total_pill_specs([
        ("Stash", {"total_value": .00001}, (0, 0), "stash"),
        ("Inventory", None, (0, 0), "gold")],
        (2560, 1440), {"chaos": 25, "exalted": 300})
    assert [t[2] for t in totals] == ["Stash: <0.01 ex"]


def test_scan_output_for_unpriced_inventory_and_combined_panels():
    frame = Box(width=2560, height=1440, size=(2560, 1440))
    app = Box(cfg={}, ninja=Mock(), _templates=([], None, None, None),
              _ensure_templates=Mock(), _progress=Mock(), show=Mock(),
              _show_scan_results=Mock())
    app.ninja.prices.return_value.rates = {"chaos": 25, "exalted": 300}
    empty = dict(matches=[], occupied_cells=1, unmatched_cells=1, total_value=0)

    def stack(x, count):
        match = dict(name="Chaos Orb", count=count, unit_value=.04, total=.04*count,
                     rect=(x, 790, 70, 70))
        return dict(matches=[match], slots=[match], occupied_cells=1,
                    unmatched_cells=0, total_value=match["total"])

    def scan(stash, inventory):
        app._show_scan_results.reset_mock()
        with patch.object(overlay, "unique_collection_matches", return_value=[]), \
             patch.object(overlay, "scan_slots", return_value=stash), \
             patch.object(overlay, "scan_inventory", return_value=inventory):
            overlay.Overlay._stash_worker(app, frame, [(22, 790, 70, 70)])
        app.show.assert_not_called()
        app._show_scan_results.assert_called_once()
        specs, _, totals, title, body = app._show_scan_results.call_args.args
        return specs, [row[2] for row in totals], title, body

    specs, totals, title, body = scan(None, empty)
    assert not specs and totals == ["No priced items found"]
    assert title == "Inventory scan" and "<0.01" not in body
    inventory = stack(1768, 9)
    specs, totals, title, body = scan(empty, inventory)
    assert len(specs) == len(totals) == 1 and totals[0].startswith("Inventory: 9.0 chaos")
    assert title == "Inventory scan" and "Stash" not in body
    specs, totals, title, body = scan(stack(22, 2), inventory)
    assert len(specs) == len(totals) == 2 and title == "Stash scan"
    assert "Combined total: 11 chaos" in body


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
