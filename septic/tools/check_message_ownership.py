#!/usr/bin/env python3
"""Reject human SMS prose outside its presentation owner; not a general string linter."""

import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
# These are delivery boundaries, not every log, web label, protocol or exception.
SINKS = {
    "sms": 1,
    "queue_message": 1,
    "broadcast": 0,
    "notify": 1,
    "administrator_notice": 0,
    "inspection_notice": 0,
    "tell": 0,
}
REPLIES = {
    "manual_reboot.py": {"command"},
    "sms_commands.py": {"incoming_reply", "_command_reply"},
    "subscriptions.py": {
        "administrator_command",
        "_change_administrator",
        "command",
        "clear_as_administrator",
    },
    "station_link.py": {"ping", "finish_ping"},
    "pairing.py": {"command"},
    "communication_tests.py": {"reply", "complete", "command"},
}


def prose(node):
    return any(
        isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and re.search(r"[A-Za-z]{2,}[ ,;:]+[a-z]{2,}", n.value)
        for n in ast.walk(node)
    )


def violations(source, filename):
    """Check direct delivery, reply returns and named reply/body assignments."""
    problems = []
    tree = ast.parse(source)

    # Follow local/global text variables to their assigned expressions. Calls into
    # the wording owner stop the walk: their arguments are facts, not inline copy.
    def bindings(nodes):
        result = {}
        for node in nodes:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        result.setdefault(target.id, []).append(node.value)
        return result

    globals_ = bindings(tree.body)

    def contains(node, values, visiting=frozenset()):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "wording"
        ):
            return False
        if isinstance(node, ast.Name):
            if node.id in visiting:
                return False
            return any(
                contains(value, values, visiting | {node.id}) for value in values.get(node.id, [])
            )
        if isinstance(node, ast.Constant):
            return prose(node)
        return any(contains(child, values, visiting) for child in ast.iter_child_nodes(node))

    scopes = [tree, *(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))]
    for scope in scopes:
        nodes = (
            list(ast.walk(scope))
            if isinstance(scope, ast.FunctionDef)
            else [
                node
                for statement in tree.body
                if not isinstance(statement, (ast.FunctionDef, ast.ClassDef))
                for node in ast.walk(statement)
            ]
        )
        values = {**globals_, **bindings(nodes)}
        for node in nodes:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                index = SINKS.get(node.func.attr)
                if (
                    index is not None
                    and len(node.args) > index
                    and contains(node.args[index], values)
                ):
                    problems.append(
                        (node.lineno, "prose at " + node.func.attr + " delivery boundary")
                    )
            if isinstance(scope, ast.FunctionDef) and scope.name in REPLIES.get(filename, set()):
                if isinstance(node, ast.Return) and node.value and contains(node.value, values):
                    problems.append((node.lineno, "prose in " + scope.name + " reply"))
            if isinstance(node, ast.Assign) and prose(node.value):
                if any(
                    isinstance(t, ast.Name) and t.id in ("reply", "acknowledgment")
                    for t in node.targets
                ):
                    problems.append((node.lineno, "inline cellphone reply wording"))
    return sorted(set(problems))


def check(root=ROOT):
    errors = []
    for path in sorted((root / "core").rglob("*.py")):
        if path.name == "sms_text.py":
            continue
        errors.extend(
            f"{path.relative_to(root)}:{line}: {reason}"
            for line, reason in violations(path.read_text(), path.name)
        )
    return errors


if __name__ == "__main__":
    errors = check()
    if errors:
        raise SystemExit("\n".join(errors))
    print("Cellphone wording ownership: PASS")
