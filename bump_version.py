"""Bump the version in version.py: 1.4.5b -> 1.4.5c, 1.4.5z -> 1.4.6a, 1.4.6 -> 1.4.6a.

    python bump_version.py          # rewrite version.py and print the new version

.github/workflows/bump-version.yml runs it after every push to main, so a seed's version (the pregame menu, the
spoiler log) says which WorldsCollide build made it. The new version must fit in the pregame menu
(menus.pregame_labels.MAX_VERSION_CHARS, "v" included); this refuses to write one that doesn't.
"""
import re
import string
import sys
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parent / "version.py"
VERSION_LINE = re.compile(r'^__version__ = "(?P<version>[^"]+)"\r?$', re.M)
VERSION = re.compile(r"^(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)(?P<letter>[a-z]?)$")


def bump(version):
    """The next version: the next letter, or the next patch with letter a after z (or with no letter)."""
    m = VERSION.match(version)
    if not m:
        raise ValueError(f"version {version!r} is not MAJOR.MINOR.PATCH with an optional a-z letter")
    major, minor, patch, letter = m["major"], m["minor"], int(m["patch"]), m["letter"]
    if not letter:
        return f"{major}.{minor}.{patch}a"
    if letter == "z":
        return f"{major}.{minor}.{patch + 1}a"
    return f"{major}.{minor}.{patch}{string.ascii_lowercase[string.ascii_lowercase.index(letter) + 1]}"


def main():
    sys.path.insert(0, str(VERSION_FILE.parent))
    from menus.pregame_labels import title_version

    with open(VERSION_FILE, encoding="utf-8", newline="") as f:  # keep its line endings as they are
        text = f.read()
    m = VERSION_LINE.search(text)
    if not m:
        sys.exit(f"no __version__ line in {VERSION_FILE}")
    new = bump(m["version"])
    title_version(new)  # raises if the pregame menu can't show it
    with open(VERSION_FILE, "w", encoding="utf-8", newline="") as f:
        f.write(text[:m.start("version")] + new + text[m.end("version"):])
    print(new)


if __name__ == "__main__":
    main()
