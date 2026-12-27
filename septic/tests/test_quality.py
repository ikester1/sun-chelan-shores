"""Check the change rules without requiring developer tools for ordinary unit runs."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


from tools.review_functions import functions, regressions
from tools.review_types import diagnostics, new_errors, type_errors


# Compare small source samples with supplied Ruff scores in place of a subprocess.
def findings(before, after, old_scores=None, new_scores=None, path="example.py"):
    old = functions(before.encode(), old_scores or {})
    new = functions(after.encode(), new_scores or {})
    return list(regressions(path, old, new))


class FunctionReviewTests(unittest.TestCase):
    # A reduction becomes the next ceiling and cannot subsidize a different function.
    def test_tighter_ceiling(self):
        code = "def first(): pass\ndef second(): pass"
        self.assertEqual(findings(code, code, {1: 25}, {1: 18}), [])
        self.assertEqual(
            findings(code, code, {1: 18}, {1: 19, 2: 11}),
            [
                "example.py:1 first: complexity 19 exceeds 18",
                "example.py:2 second: complexity 11 exceeds 10",
            ],
        )
        self.assertEqual(findings(code, code, {1: 18}, {}), [])

    # Line moves must preserve both the old score and any missing comment allowance.
    def test_identity(self):
        code = "class A:\n    def send(self): pass"
        changed = "\n" + code + "\nclass B:\n    def send(self): pass"
        self.assertEqual(
            findings(code, changed, {2: 17}, {3: 17, 5: 12}),
            [
                "example.py:5 B.send: complexity 12 exceeds 10",
                "example.py:5 B.send: add a purpose comment or docstring",
            ],
        )

    # A second definition cannot suppress checks on an earlier one or inherit its score.
    def test_repeated_name(self):
        code = "# Send a notification.\ndef send(): pass\n"
        self.assertEqual(len(findings(code, code * 2, {2: 18}, {2: 19, 4: 12})), 2)

    # Allow either form of purpose note, even for decorated methods and nested functions.
    def test_purpose(self):
        code = """class A:
    # Handle delayed deliveries.
    @classmethod
    async def send(cls):
        def retry():
            'Repeat a failed attempt.'
"""
        self.assertEqual(findings("", code), [])
        self.assertEqual(len(findings(code, code.replace("Repeat a failed attempt.", " "))), 1)
        for comment in [
            "#",
            "# noqa",
            "# type: ignore",
            "# fmt: off",
            "# ----",
            "# Wrong indent.\n",
        ]:
            with self.subTest(comment=comment):
                self.assertEqual(
                    len(findings(code, code.replace("# Handle delayed deliveries.", comment))), 1
                )


class TypeReviewTests(unittest.TestCase):
    # Check each public slot, including parameters added to a legacy method.
    def test_public_signatures(self):
        path = "septic/targets/adapter.py"
        old = "class A:\n    def send(self, recipient): pass"
        new = old.replace("recipient)", "recipient, /, *args, now, **kwargs)")
        self.assertEqual(findings(old, old, path=path), [])
        self.assertEqual(
            findings(old, new, path=path),
            [f"{path}:2 A.send: add type annotations for args, kwargs, now"],
        )
        typed = old.replace("recipient):", "recipient: str) -> None:")
        self.assertEqual(findings(old, typed, path=path), [])
        self.assertIn("recipient, return", findings(typed, old, path=path)[0])
        for weak in ["Any", "typing.Any", "'Any'"]:
            self.assertIn("recipient", findings(typed, typed.replace("str", weak), path=path)[0])

    # Apply incremental typing to runtime interfaces, allowing private and test helpers.
    def test_scope(self):
        code = """class Clock:
    # Set the initial offset.
    def __init__(self, offset): pass
    # Read the time.
    @classmethod
    def read(cls) -> int:
        # Convert to seconds.
        def convert(value): return value
        return convert(1)
    # Reset the clock.
    def _reset(self): pass
"""
        self.assertEqual(findings("", code), [])
        path = "septic/core/clock.py"
        self.assertEqual(
            findings("", code, path=path),
            [f"{path}:3 Clock.__init__: add type annotations for offset, return"],
        )
        self.assertEqual(len(findings("", code, path=path + "i")), 1)

    # The pinned mypy JSON formatter exits 1 even when it reports only a note.
    def test_mypy_notes_and_errors(self):
        note = json.dumps({"severity": "note", "message": "Untyped function body"})
        with TemporaryDirectory() as temp, patch("tools.review_types.subprocess.run") as run:
            root = Path(temp)
            run.return_value = subprocess.CompletedProcess(["mypy"], 1, note)
            self.assertEqual(type_errors(root), [])
            (root / "a.py").write_text("x: int = 'wrong'\n")
            error = {
                "file": "a.py",
                "line": 1,
                "severity": "error",
                "code": "assignment",
                "message": "bad type",
            }
            run.return_value = subprocess.CompletedProcess(
                ["mypy"], 1, note + "\n" + json.dumps(error)
            )
            self.assertEqual(len(list(new_errors([], type_errors(root)))), 1)

    # A missing, unreadable or unexpected diagnostic must never give a clean result.
    def test_mypy_invocation_failures(self):
        with patch("tools.review_types.subprocess.run") as run:
            for status, output, failure in (
                (1, "", subprocess.CalledProcessError),
                (2, '{"severity":"note","message":"aborted"}', subprocess.CalledProcessError),
                (1, "not JSON", ValueError),
                (1, '{"severity":"note"}', ValueError),
                (1, '{"severity":"unexpected"}', ValueError),
            ):
                with self.subTest(status=status, output=output), self.assertRaises(failure):
                    run.return_value = subprocess.CompletedProcess(["mypy"], status, output)
                    type_errors(Path.cwd())

    # An old error may move with its line, but cannot excuse another occurrence or statement.
    def test_type_errors(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.py").write_text("a = 1\na = 1\nb = 1\n")
            row = dict(file="a.py", severity="error", message="bad assignment", code="assignment")
            output = "\n".join(json.dumps(dict(row, line=line)) for line in (1, 2, 3))
            first, moved, other = diagnostics(root, output)
            self.assertEqual(list(new_errors([first], [moved])), [])
            self.assertEqual(len(list(new_errors([first], [moved, moved]))), 1)
            self.assertEqual(len(list(new_errors([first], [other]))), 1)
            self.assertEqual(len(list(new_errors([], [first]))), 1)
