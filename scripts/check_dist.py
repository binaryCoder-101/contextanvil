"""Checks the two files of a release before anybody can download them.

python scripts/check_dist.py dist [v0.1.0]

With a tag, the version and the changelog must belong to it.
"""

from __future__ import annotations

import re
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
# All that may be in the source archive. What isn't here could be a private note or a key.
ALLOWED = re.compile(
    r"src/contextanvil/.+\.(py|typed)|(CHANGELOG|README)\.md|LICENSE|PKG-INFO|pyproject\.toml|\.gitignore"
)


def problems(folder: Path, tag: str | None) -> list[str]:
    """Everything that speaks against a release, as sentences."""
    [sdist], [wheel] = folder.glob("*.tar.gz"), folder.glob("*.whl")
    with tarfile.open(sdist) as archive:
        source = [m.name.partition("/")[2] for m in archive.getmembers() if m.isfile()]
    with zipfile.ZipFile(wheel) as archive:
        installed = archive.namelist()
        [metadata] = [name for name in installed if name.endswith(".dist-info/METADATA")]
        head, _, readme = archive.read(metadata).decode().partition("\n\n")

    found = [f"{name} must not be in the sdist" for name in source if not ALLOWED.fullmatch(name)]
    found += [
        f"{name} must not be in the wheel"
        for name in installed
        if not re.match(r"contextanvil(-[^/]+\.dist-info)?/", name)
    ]
    modules = {p.relative_to(ROOT / "src").as_posix() for p in (ROOT / "src").rglob("*.py")}
    found += [f"{name} is missing in the wheel" for name in sorted(modules - set(installed))]

    # PyPI shows the README, but it has no other files of the repository.
    targets = re.findall(r'\]\(([^)\s]+)\)|(?:src|href)="([^"]+)"', readme)
    links = {a or b for a, b in targets}
    found += [
        f"the README's link {link} does not work on PyPI"
        for link in sorted(links)
        if not link.startswith(("https://", "#"))
    ]

    if tag:
        version = re.search(r"^Version: (.+)$", head, re.MULTILINE)
        if version is None or tag != f"v{version[1]}":
            found.append(f"the tag is {tag}, the package's version is {version and version[1]}")
        if f"\n## [{tag[1:]}] - " not in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"):
            found.append(f"CHANGELOG.md has no section for {tag[1:]}")
    return found


if __name__ == "__main__":
    result = problems(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)
    print("\n".join(result) or "The release files are fine.")
    sys.exit(bool(result))
