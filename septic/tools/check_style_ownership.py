#!/usr/bin/env python3
"""Reject copies of audience/style guidance and PDF style values typed outside their owners."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT.parent
# The only owners of audience background, writing rules and PDF appearance.
OWNERS = ("style_guide.md", "docs/audience-profile.md")
STYLE_FILE = "septic/docs/guides/pdf-style.ini"
# A shared run of this many words is treated as a copied rule rather than common phrasing.
COPY_WORDS = 8
SCANNED_SUFFIXES = {".md", ".txt", ".py"}
# Dated evidence and history may quote earlier guidance; generated and private data are not sources.
SKIPPED_FOLDERS = {
    "build",
    "dist",
    "work",
    ".local",
    ".git",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "verification",
    "history",
    "reviews",
    "test-results",
}
SKIPPED_FILES = {"CHANGELOG.md", "check_style_ownership.py", "test_style_ownership.py"}
# PDF builders must read these values from the appearance settings file.
BUILDERS = (
    "septic/tools/build_homeowner_guide.py",
    "septic/docs/sources/notebook/build_notebook.py",
)
STYLE_LITERALS = {
    r"HexColor\(\s*['\"]#": "color",
    r"\bfont(?:Size|Name)\s*=\s*['\"\d]": "font or size",
    r"\.fontSize\s*=\s*\d|\bleading\s*=\s*\d|\.leading\s*=\s*\d": "size or line spacing",
    r"\b(?:left|right|top|bottom)Margin\s*=\s*\d|\bpagesize\s*=\s*\(\s*\d": "page margin or size",
    r"PADDING['\"]\s*,\s*\([^)]*\)\s*,\s*\([^)]*\)\s*,\s*\d": "table padding",
    r"<font [^>]*(?:size|color)=\"[#\d]|<link [^>]*color=\"#": "inline text style",
}


# Reduce text to lowercase words so formatting and punctuation do not hide a copy.
def words(text):
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    # Blank link targets in place so reported line numbers stay accurate.
    text = re.sub(r"\]\([^)]*\)", lambda match: " " * len(match.group(0)), text)
    return [
        (match.group(0), match.start())
        for match in re.finditer(r"[a-z0-9]+(?:'[a-z]+)?", text.lower())
    ]


# Collect every run of COPY_WORDS consecutive words in the owner files.
def owner_runs(repository=REPOSITORY):
    runs = set()
    for name in OWNERS:
        path = repository / name
        if path.is_file():
            tokens = [word for word, _ in words(path.read_text(encoding="utf-8"))]
            runs.update(
                tuple(tokens[i : i + COPY_WORDS]) for i in range(len(tokens) - COPY_WORDS + 1)
            )
    return runs


# Report each copied passage once, with its line number and the copied words.
def copies(text, runs, label):
    tokens = words(text)
    plain = [word for word, _ in tokens]
    matched = [tuple(plain[i : i + COPY_WORDS]) in runs for i in range(len(plain) - COPY_WORDS + 1)]
    problems, index = [], 0
    while index < len(matched):
        if not matched[index]:
            index += 1
            continue
        end = index
        while end + 1 < len(matched) and matched[end + 1]:
            end += 1
        line = text.count("\n", 0, tokens[index][1]) + 1
        excerpt = " ".join(plain[index : end + COPY_WORDS])
        if len(excerpt) > 90:
            excerpt = excerpt[:87] + "..."
        problems.append(f'{label}:{line}: copies audience/style guidance: "{excerpt}"')
        index = end + COPY_WORDS
    return problems


# Report style values written directly into a PDF builder instead of the settings file.
def literals(text, label):
    problems = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for pattern, kind in STYLE_LITERALS.items():
            if re.search(pattern, line):
                problems.append(
                    f"{label}:{number}: {kind} typed into a PDF builder; set it in {STYLE_FILE}"
                )
    return problems


# List current project text that should link to the owners rather than repeat them.
def scanned(repository=REPOSITORY):
    owners = {repository / name for name in OWNERS}
    for path in sorted(repository.rglob("*")):
        relative = path.relative_to(repository)
        if (
            path.suffix in SCANNED_SUFFIXES
            and path.is_file()
            and path not in owners
            and path.name not in SKIPPED_FILES
            and not SKIPPED_FOLDERS.intersection(relative.parts[:-1])
        ):
            yield path, relative.as_posix()


# Run both ownership checks; a standalone septic archive without the owners checks builders only.
def check(repository=REPOSITORY):
    problems = []
    runs = owner_runs(repository)
    if runs:
        for path, label in scanned(repository):
            problems += copies(path.read_text(encoding="utf-8", errors="replace"), runs, label)
    for name in BUILDERS:
        path = repository / name
        if path.is_file():
            problems += literals(path.read_text(encoding="utf-8"), name)
    return problems


if __name__ == "__main__":
    found = check()
    if found:
        print("\n".join(found))
        print(
            "\nLink to style_guide.md or docs/audience-profile.md instead of repeating them,"
            f" and keep PDF appearance values in {STYLE_FILE}."
        )
        sys.exit(1)
    print("Audience/style ownership: PASS")
