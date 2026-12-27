"""Compare Python functions by file and enclosing names, independent of line numbers."""

import ast
from collections import Counter
from dataclasses import dataclass
import json
import re
import subprocess
import sys

LIMIT = 10


@dataclass(frozen=True)
class Function:
    line: int
    complexity: int
    purpose: bool
    public: bool
    missing_types: frozenset[str]


# Distinguish methods, nested helpers and repeated definitions in source order.
def definitions(tree, prefix="", nested=False, method=False):
    for child in ast.iter_child_nodes(tree):
        scope = prefix
        in_function = nested
        in_class = method
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope += child.name + "."
            in_class = isinstance(child, ast.ClassDef)
            if not in_class:
                in_function = True
                public = not child.name.startswith("_") or child.name in ("__init__", "__call__")
                yield scope[:-1], child, public and not nested, method
        yield from definitions(child, scope, in_function, in_class)


# Accept prose immediately above a decorator or definition, or a function docstring.
def has_purpose(node, lines):
    if (ast.get_docstring(node) or "").strip():
        return True
    first = node.decorator_list[0] if node.decorator_list else node
    if first.lineno == 1:
        return False
    comment = lines[first.lineno - 2]
    if not comment.startswith(" " * node.col_offset + "#"):
        return False
    text = comment[node.col_offset + 1 :].strip()
    directive = re.match(r"(noqa\b|(?:type|fmt|ruff|mypy|pyright|pragma)\s*:|!)", text, re.I)
    return any(char.isalpha() for char in text) and not directive


# Apply the same ceiling to both versions, even if a line suppresses lint warnings.
def complexity_scores(path, source):
    command = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "--isolated",
        "--no-cache",
        "--ignore-noqa",
        "--select",
        "C901",
        "--config",
        f"lint.mccabe.max-complexity={LIMIT}",
        "--output-format",
        "json",
        "--stdin-filename",
        path,
        "-",
    ]
    result = subprocess.run(command, input=source, stdout=subprocess.PIPE)
    if result.returncode not in (0, 1):
        result.check_returncode()
    scores = {}
    for item in json.loads(result.stdout):
        match = re.search(r"\((\d+) > \d+\)", item["message"])
        if not match:
            raise ValueError(item["message"])
        scores[item["location"]["row"]] = int(match[1])
    return scores


# A bare Any still leaves callers without a useful contract.
def unspecified(annotation):
    if annotation is None:
        return True
    value = annotation.value if isinstance(annotation, ast.Constant) else ast.unparse(annotation)
    return value in ("Any", "typing.Any")


# Include positional-only and keyword-only parameters, variadic arguments and returns.
def missing_types(node, method):
    args = node.args
    positional = args.posonlyargs + args.args
    if method and positional and positional[0].arg in ("self", "cls"):
        positional = positional[1:]
    parameters = [*positional, *args.kwonlyargs, args.vararg, args.kwarg]
    gaps = {arg.arg for arg in parameters if arg and unspecified(arg.annotation)}
    if unspecified(node.returns):
        gaps.add("return")
    return frozenset(gaps)


# Ruff reports only functions above the limit. Others may grow up to the limit.
def functions(source, scores):
    lines = source.decode("utf-8").splitlines()
    result = {}
    counts = Counter()
    for name, node, public, method in definitions(ast.parse(source)):
        counts[name] += 1
        result[name, counts[name]] = Function(
            node.lineno,
            scores.get(node.lineno, LIMIT),
            has_purpose(node, lines),
            public,
            missing_types(node, method),
        )
    return result


# Compare each function separately so fixing one cannot pay for a regression elsewhere.
def regressions(path, before, after):
    for key, current in after.items():
        previous = before.get(key)
        where = f"{path}:{current.line} {key[0]}"
        ceiling = previous.complexity if previous else LIMIT
        if current.complexity > ceiling:
            yield f"{where}: complexity {current.complexity} exceeds {ceiling}"
        if not current.purpose and (not previous or previous.purpose):
            yield f"{where}: add a purpose comment or docstring"
        if current.public and path.startswith(("septic/core/", "septic/targets/")):
            allowed = previous.missing_types if previous else frozenset()
            gaps = sorted(current.missing_types - allowed)
            if gaps:
                yield f"{where}: add type annotations for {', '.join(gaps)}"
