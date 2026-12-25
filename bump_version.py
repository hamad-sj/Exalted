"""Advance the local release number and rename the Windows launcher together."""
import argparse
from pathlib import Path
import re


def version_tuple(value):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", value):
        raise ValueError("Expected major.minor.patch")
    return tuple(map(int, value.split(".")))


def bump(root, new):
    version = root / "VERSION"
    old = version.read_text(encoding="ascii").strip()
    if version_tuple(new) <= version_tuple(old):
        raise ValueError("Choose a version higher than " + old)
    source = root / f"Exalted-v{old}.cmd"
    target = root / f"Exalted-v{new}.cmd"
    if target.exists():
        raise FileExistsError(target)
    pending = root / "VERSION.tmp"
    with pending.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(new + "\n")
    try:
        source.rename(target)
        try:
            pending.replace(version)
        except OSError:
            target.rename(source)
            raise
    finally:
        pending.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    args = parser.parse_args()
    try:
        print(bump(Path(__file__).resolve().parent, args.version).name)
    except (OSError, ValueError) as error:
        parser.error(str(error))
