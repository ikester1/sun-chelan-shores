"""Measure shared application source in a built archive, excluding tests and tooling."""

import ast
import io
import json
from pathlib import PurePosixPath
import tarfile
import tokenize


# Count occupied Python source lines, excluding comments, blanks and docstrings.
def python_lines(source):
    tree = ast.parse(source)
    docs = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (
            isinstance(body, list)
            and body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            docs.update(range(body[0].lineno, body[0].end_lineno + 1))
    ignored = {
        tokenize.ENCODING,
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
    return len(
        {
            t.start[0]
            for t in tokenize.generate_tokens(io.StringIO(source).readline)
            if t.type not in ignored and t.start[0] not in docs
        }
    )


# Derive counts from shipped files rather than inflating the denominator with repository assets.
def measure(archive_path):
    common = specific = scripts = html = 0
    with tarfile.open(archive_path) as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            rel = PurePosixPath(*PurePosixPath(member.name).parts[1:])
            path = str(rel)
            if not (
                path.startswith("core/")
                or path.startswith("targets/")
                or path.startswith(("etc/", "www/"))
            ):
                continue
            source = archive.extractfile(member).read().decode("utf-8", errors="replace")
            if rel.suffix == ".py":
                if path.startswith("core/"):
                    common += python_lines(source)
                else:
                    specific += python_lines(source)
            elif path.startswith(("etc/", "www/")):
                scripts += sum(
                    bool(line.strip()) and not line.lstrip().startswith("#")
                    for line in source.splitlines()
                )
            elif rel.suffix == ".html":
                html += sum(bool(line.strip()) for line in source.splitlines())
    return {
        "shared_python_lines": common,
        "target_python_lines": specific,
        "shared_python_percent": round(100 * common / (common + specific), 1)
        if common + specific
        else None,
        "native_script_metadata_lines": scripts,
        "html_nonblank_lines": html,
        "method": "Occupied Python source lines excluding comments/docstrings; tests/tools/vendor/docs excluded. Scripts/HTML reported separately; not behavioral equivalence.",
    }


# Print a reproducible artifact report from the command line.
def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    args = parser.parse_args()
    print(json.dumps(measure(args.archive), indent=2))


if __name__ == "__main__":
    main()
