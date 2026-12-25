"""Build the Windows ZIP from HEAD. Pass --publish to create a GitHub Release."""
import argparse
import hashlib
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
REPO = "hamad-sj/Exalted"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8").strip()


def build(commit):
    version = git("show", f"{commit}:VERSION")
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        raise SystemExit("Invalid VERSION")
    tag = f"v{version}"
    name = f"Exalted-{tag}"
    changes = git("show", f"{commit}:CHANGELOG.md")
    sections = re.split(r"^## ", changes, flags=re.M)
    entry = sections[1] if len(sections) > 1 else ""
    heading, _, body = entry.partition("\n")
    if not heading.startswith(tag + " ") or not body.strip():
        raise SystemExit("The newest changelog entry must describe " + tag)

    files = git("ls-tree", "-r", "--name-only", commit).splitlines()
    launchers = [p for p in files if re.fullmatch(r"Exalted-v[^/]+\.cmd", p)]
    if launchers != [name + ".cmd"]:
        raise SystemExit("Expected exactly one numbered launcher for " + tag)
    required = {"VERSION", "LICENSE", "README.md", "CHANGELOG.md", "requirements.txt",
                "craft_pools.csv", "guide-example.json", "exalt.cmd", "Setup.cmd",
                "Sync.cmd", name + ".cmd", "overlay.py", "check.py", "sync.py"}
    selected = required | {p for p in files if re.fullmatch(r"(?:tests/test_)?[\w-]+\.py", p)}
    DIST.mkdir(exist_ok=True)
    archive = DIST / (name + ".zip")
    git("archive", "--format=zip", f"--prefix={name}/", f"--output={archive}",
        commit, "--", *sorted(selected))
    with ZipFile(archive) as package:
        if package.testzip() or not any(p.startswith("tests/") for p in selected):
            raise SystemExit("Corrupt archive or missing tests")
        for path in selected:
            data = package.read(f"{name}/{path}")
            if path.endswith(".cmd") and b"\r\n" not in data:
                raise SystemExit("Expected Windows line endings in " + path)
            if path.endswith(".py"):
                compile(data, path, "exec")

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    notes = DIST / "notes.md"
    notes.write_text(
        f"Download **{archive.name}** under Assets and extract the whole folder.\n\n"
        f"### What's changed\n\n{body.strip()}\n\n"
        "### Windows setup\n\n"
        "1. Install [64-bit Python 3.13](https://www.python.org/downloads/windows/) with Tcl/Tk and enable PATH.\n"
        f"2. Run `Setup.cmd` once, then open `{name}.cmd`.\n"
        "3. Hover over gear in PoE2 and press **Ctrl+E** to try **Improve**.\n\n"
        f"SHA-256 for `{archive.name}`\n\n`{digest}`\n", encoding="utf-8")
    print(f"Validated {archive.name} ({len(selected)} files)")
    return tag, archive, notes


def publish(commit, tag, archive, notes):
    refs = subprocess.check_output(
        ["gh", "api", f"repos/{REPO}/git/matching-refs/tags/{tag}", "--jq", ".[].ref"],
        cwd=ROOT, text=True).splitlines()
    if f"refs/tags/{tag}" in refs:
        subprocess.run(["gh", "release", "view", tag, "--repo", REPO], cwd=ROOT, check=True)
        print("Release already exists. Leaving it unchanged.")
        return
    subprocess.run(["gh", "release", "create", tag, str(archive), "--repo", REPO,
                    "--target", commit, "--title", f"Exalted {tag}", "--notes-file", str(notes)],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    head = git("rev-parse", "HEAD")
    release = build(head)
    if args.publish:
        publish(head, *release)
