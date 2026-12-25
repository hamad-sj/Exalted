from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = "Exalted-v" + (ROOT / "VERSION").read_text().strip() + ".cmd"


def test_launcher_syncs_before_overlay_even_if_offline():
    launcher = (ROOT / LAUNCHER).read_text().lower()
    assert launcher.count(" sync.py") == 1
    between = launcher.split(" sync.py")[1].split(" overlay.py")[0]
    assert "if errorlevel 1 echo" in between and "cached" in between
    assert "pause" not in between and "exit" not in between and "goto" not in between
    assert launcher.index(" sync.py") < launcher.index(" overlay.py")
    assert "sync.cmd" not in launcher
    assert list(ROOT.glob("Exalted-v*.cmd")) == [ROOT / LAUNCHER]


def test_release_version_matches_changelog_and_http_client():
    import re
    from app_version import TITLE, VERSION
    import market

    assert re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", VERSION)
    assert TITLE == f"Exalted v{VERSION}"
    assert market.AGENT.startswith(f"Exalted/{VERSION} ")
    changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.findall(r"^## v(\d+\.\d+\.\d+) ", changes, re.M)[0] == VERSION


def test_launchers_report_version_without_sync_or_setup():
    import shutil
    import subprocess
    import sys
    import tempfile

    if sys.platform != "win32":
        from unittest import SkipTest
        raise SkipTest("Requires Windows")
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("VERSION", LAUNCHER, "exalt.cmd"):
            shutil.copyfile(ROOT / name, Path(tmp) / name)
        for name in (LAUNCHER, "exalt.cmd"):
            result = subprocess.run(["cmd.exe", "/d", "/c", name, "--version"], cwd=tmp,
                                    capture_output=True, text=True, timeout=5, check=True)
            assert result.stdout.strip() == (ROOT / "VERSION").read_text().strip()


def test_bump_renames_launcher_and_preserves_content():
    from tempfile import TemporaryDirectory
    from bump_version import bump

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        version = root / "VERSION"
        version.write_text("0.2.1\n")
        old = root / "Exalted-v0.2.1.cmd"
        new = root / "Exalted-v0.2.2.cmd"
        old.write_bytes(b"launch")
        for invalid in ("0.2.1", "0.2.0", "../oops", "0.02.2"):
            try:
                bump(root, invalid)
            except ValueError:
                continue
            raise AssertionError(invalid)
        new.write_bytes(b"existing")
        try:
            bump(root, "0.2.2")
        except FileExistsError:
            pass
        else:
            raise AssertionError("Overwrote existing launcher")
        assert new.read_bytes() == b"existing" and version.read_text().strip() == "0.2.1"
        new.unlink()
        bump(root, "0.2.2")
        assert version.read_text().strip() == "0.2.2"
        assert not old.exists() and new.read_bytes() == b"launch"
