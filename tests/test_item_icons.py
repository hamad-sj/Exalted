import io
import json
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import item_icons
import market
import overlay
import price_sources
import stash_scan


def sample():
    buffer = io.BytesIO()
    Image.new("RGBA", (28, 28), "gold").save(buffer, "PNG")
    return buffer.getvalue()


def test_exalt_eye_cache_reused_by_url_and_name_only():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        original = root / "exalt-eye-main" / "icons"
        original.mkdir(parents=True)
        target = root / "Exalted" / "icons"
        data = sample()
        items, exchange = {}, []
        for i in range(102):
            name = f"Orb {i}"
            url = f"https://assets.poe.ninja/{i}.webp"
            file = f"orb-{i}.webp"
            items[name] = {"file":file, "url":url, "name":name}
            exchange.append({"name":name, "image":url})
            (original / file).write_bytes(data)
        items["Orb 100"]["url"] += "?old"
        (original / "orb-101.webp").write_bytes(b"damaged")
        (original / "manifest.json").write_text(json.dumps({"items":items}), encoding="utf8")
        (original / "templates.npz").write_bytes(b"untrusted")
        with patch.object(item_icons,"__file__",str(root/"Exalted"/"item_icons.py")), \
             patch.object(stash_scan,"ICONS_DIR",target), \
             patch.object(stash_scan,"MANIFEST_PATH",target/"manifest.json"), \
             patch.object(stash_scan,"EXCHANGE_CATEGORIES",["Currency"]), \
             patch.object(stash_scan,"UNIQUE_CATEGORIES",[]), \
             patch.object(stash_scan,"_http_json",return_value=({"items":exchange},0)), \
             patch.object(market,"ICONS",target), \
             patch.object(market,"request",return_value=(data,{})) as get, \
             redirect_stdout(io.StringIO()):
            result = stash_scan.ensure_icons("Test",allow_download=True,
                                             sources=item_icons.source_icons())
            assert len(result["items"]) == 102
            assert get.call_count == 2
            assert {call.args[0] for call in get.call_args_list} == {
                exchange[100]["image"], exchange[101]["image"]}
            assert (target / "orb-0.webp").read_bytes() == data
            assert not (target / "templates.npz").exists()
            assert (original / "orb-101.webp").read_bytes() == b"damaged"
            col = item_icons.strip(result,"Test",[None,"ORB 1","unavailable"],20)
            assert col.size == (25,60) and col.getbbox() == (0,20,19,39)
            assert item_icons.strip(result,"Other",["Orb 1"],20) is None
            assert item_icons.strip(result,"Test",["No icon"],20) is None


def test_reject_external_paths_and_unapproved_urls():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        items = {str(i):{"file":name, "url":"https://assets.poe.ninja/orb"}
                 for i,name in enumerate(["../orb.webp",r"..\orb.webp","x.py","LPT1.webp",
                                          "aux.webp","C:/orb.webp","a.webp:stream",None])}
        items["Wrong server"] = {"file":"orb.webp","url":"https://invalid.example/a"}
        (root/"manifest.json").write_text(json.dumps({"items":items}), encoding="utf8")
        assert not item_icons.source_icons(root)


def test_exchange_icon_rows_follow_prices():
    prices = price_sources.NinjaPrices("Test",rates={"chaos":20, "exalted":200},
                                       categories={"Currency":[("Orb",.05)]})
    icons = {}
    lines = overlay.exchange_lines(prices, icons=icons)
    assert len(icons) == 3
    assert all(lines[i].startswith(name) for i,name in icons.items())


def test_reject_oversized_or_invalid_icon():
    for raw in [b"x"*2_000_001, b"not an image"]:
        try:
            market.decode_icon(raw)
        except (ValueError, OSError):
            continue
        raise AssertionError("Bad icon accepted")
