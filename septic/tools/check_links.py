"""Check local Markdown references, including links into renamed sections."""

from functools import lru_cache
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit


def markdown(path: Path) -> str:
    """Ignore fenced examples and inline code in the project's Markdown."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^ *```[^\n]*\n.*?^ *```", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


@lru_cache(maxsize=None)
def headings(path: Path) -> set[str]:
    """Use the same heading anchors as the printed fixture guide, including repeated names."""
    found = set()
    for title in re.findall(r"^#+ (.*)$", path.read_text(encoding="utf-8"), re.M):
        base = re.sub(r"[^\w -]", "", title.lower().strip()).replace(" ", "-")
        anchor = base
        n = 0
        while anchor in found:
            n += 1
            anchor = f"{base}-{n}"
        found.add(anchor)
    return found


def check(root: Path, files: set[str]) -> None:
    """Require destinations in the publication, so ignored local files cannot hide a broken link."""
    headings.cache_clear()
    targets = {root / name for name in files}
    targets.update(
        parent for name in files for parent in (root / name).parents if parent.is_relative_to(root)
    )
    errors = []
    for name in sorted(files):
        if not name.endswith(".md"):
            continue
        source = root / name
        for link in re.findall(r"\]\(([^\s)]+)\)", markdown(source)):
            ref = urlsplit(link)
            if ref.scheme or ref.netloc:
                continue
            path = source.parent / unquote(ref.path) if ref.path else source
            path = Path(os.path.normpath(path))
            if path not in targets:
                errors.append(f"{name}: missing {link}")
            elif (
                ref.fragment
                and path.suffix == ".md"
                and unquote(ref.fragment) not in headings(path)
            ):
                errors.append(f"{name}: missing heading in {link}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("Local Markdown links and headings match.", flush=True)


def check_repository(root: Path) -> None:
    """Inspect all tracked references, including links from unchanged pages."""
    data = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    files = os.fsdecode(data).split("\0")
    check(root, {name for name in files if name and (root / name).is_file()})


if __name__ == "__main__":
    check_repository(Path(__file__).resolve().parents[2])
