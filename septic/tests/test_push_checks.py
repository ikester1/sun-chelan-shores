"""Exercise verification selection without starting a simulator or allocating a real number."""

import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import check_links, prepare_distribution as release, push_checks as checks


class SelectionTests(unittest.TestCase):
    def tasks(self, *paths: str) -> set[str]:
        """Follow outgoing repository paths through to the actual commands."""
        return set(checks.commands(checks.checks_for(set(paths)), "origin/main"))

    def test_documentation(self):
        """A guide renderer gets its own tests, not the pump simulation suite."""
        self.assertEqual(self.tasks("README.md", "septic/docs/development.md"), set())
        self.assertEqual(self.tasks("guides/monitor_guide.pdf"), {"focused", "print"})
        for name in (
            "tools/guides/build_guides.py",
            "septic/docs/sources/notebook/build_notebook.py",
        ):
            self.assertEqual(self.tasks(name), {"quality", "focused", "print"})
        self.assertEqual(self.tasks("septic/tools/prepare_distribution.py"), {"quality", "focused"})
        self.assertEqual(
            checks.checks_for({"septic/docs/sources/software-maintainer-reference.md"}),
            {"maintainer"},
        )
        self.assertEqual(self.tasks("septic/tests/test_push_checks.py"), {"quality", "focused"})

    def test_previous_guide_push(self):
        """The illustrated monitor work needs print tests without starting the simulator."""
        tasks = self.tasks(
            "tools/guides/test_notebook_proof.py",
            "septic/docs/sources/notebook/monitor.txt",
            "septic/bench-fixture/pcb/assembly-and-test.md",
            "guides/monitor_service_guide.pdf",
        )
        self.assertEqual(tasks, {"quality", "print", "fixture-guide", "focused"})

    def test_hardware_and_fixture(self):
        """A fixture illustration, board drawing and firmware edit have different risks."""
        self.assertIn("electrical", checks.checks_for({"septic/docs/engineering/a/b.kicad_sch"}))
        pcb = "septic/bench-fixture/pcb/"
        self.assertEqual(checks.checks_for({pcb + "das-fixture.kicad_pcb"}), {"fixture-board"})
        self.assertEqual(self.tasks(pcb + "assembly-and-test.md"), {"fixture-guide"})
        self.assertEqual(
            self.tasks("septic/bench-fixture/fixture/setup/portal.py"), {"quality", "fixture"}
        )

    def test_software_and_mixed_changes(self):
        """Retain print and browser checks alongside the suite without duplicating quality."""
        for name in (
            "septic/core/hardware.py",
            "septic/targets/advantech/etc/run",
            "septic/targets/simulator/config.json",
            "septic/docs/engineering/tank-reference.json",
            "septic/tools/package.py",
            "unknown.py",
        ):
            with self.subTest(name=name):
                self.assertEqual(self.tasks(name, "notebook/household.pdf"), {"suite", "print"})
        self.assertEqual(self.tasks("septic/core/web/visitor.html"), {"suite", "browser"})
        self.assertEqual(
            self.tasks("septic/targets/simulator/web/phone.html"), {"suite", "browser"}
        )

    def test_release_requires_explicit_choice_and_success(self):
        """The previous push command and --full must never allocate an installer number."""
        with (
            contextlib.redirect_stdout(io.StringIO()),
            patch.object(release, "verify_push") as verify,
            patch.object(release, "prepare") as prepare,
        ):
            for extra in ([], ["--full"]):
                with patch.object(
                    sys, "argv", ["prepare_distribution.py", "--base", "origin/main", *extra]
                ):
                    release.main()
                prepare.assert_not_called()
            with patch.object(sys, "argv", ["prepare_distribution.py", "--windows-release"]):
                verify.side_effect = subprocess.CalledProcessError(1, "test")
                with self.assertRaises(subprocess.CalledProcessError):
                    release.main()
                prepare.assert_not_called()
                verify.side_effect = None
                release.main()
            verify.assert_called_with("origin/main", full=True, fresh=False)
            prepare.assert_called_once_with("origin/main")

    def test_relative_links(self):
        """An unchanged page can point to a renamed heading or an unpublished file."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "[Go](other.md#lift-station)\n[Web](https://example.org)\n"
            )
            other = root / "other.md"
            other.write_text("## Lift Station\n")
            files = {"README.md", "other.md"}
            check_links.check(root, files)
            other.write_text("## Changed\n")
            with self.assertRaisesRegex(SystemExit, "missing heading"):
                check_links.check(root, files)
            with self.assertRaisesRegex(SystemExit, "missing other"):
                check_links.check(root, {"README.md"})


class ReuseTests(unittest.TestCase):
    def setUp(self):
        """Use a disposable Git index and one small command with an observable effect."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.root = self.repo / "septic"
        self.root.mkdir()
        (self.root / ".gitignore").write_text("/build/\n")
        self.source = self.root / "main.py"
        self.source.write_text("initial")
        self.git("init", "-q")
        self.git("add", ".")
        self.git(
            "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base"
        )
        self.git("tag", "original")
        self.source.write_text("edited")
        self.git("add", ".")
        self.count = self.repo / ".git" / "runs"
        command = "from pathlib import Path; Path('../.git/runs').open('a').write('x')"
        self.command = [sys.executable, "-c", command]
        ctx = contextlib.ExitStack()
        self.addCleanup(ctx.close)
        ctx.enter_context(contextlib.redirect_stdout(io.StringIO()))
        ctx.enter_context(patch.object(checks, "ROOT", self.root))
        ctx.enter_context(patch.object(checks, "REPO", self.repo))
        ctx.enter_context(patch.object(release, "REPO", self.repo))
        ctx.enter_context(patch.object(checks, "commands", return_value={"suite": self.command}))

    def git(self, *args: str) -> None:
        """Keep test history and Git settings local to the temporary folder."""
        subprocess.run(["git", *args], cwd=self.repo, check=True)

    def test_same_tree_and_base(self):
        """Reuse a development check at push time only while its inputs match."""
        checks.run_checks({"suite"}, "HEAD", fresh=True)
        checks.run_checks({"suite"}, "original")
        self.assertEqual(self.count.read_text(), "x")
        self.source.write_text("later")
        checks.run_checks({"suite"}, "original")
        self.git("add", ".")
        checks.run_checks({"suite"}, "original")
        checks.run_checks({"suite"}, "original")
        self.assertEqual(self.count.read_text(), "xxx")
        checks.run_checks({"suite"}, "original", fresh=True)
        self.assertEqual(self.count.read_text(), "xxxx")

    def test_failed_retry(self):
        """A failed fresh run must discard the previous success."""
        checks.run_checks({"suite"}, "HEAD")
        self.command[-1] += "; raise SystemExit(1)"
        with self.assertRaises(subprocess.CalledProcessError):
            checks.run_checks({"suite"}, "HEAD", fresh=True)
        self.command[-1] = self.command[-1].removesuffix("; raise SystemExit(1)")
        checks.run_checks({"suite"}, "HEAD")
        self.assertEqual(self.count.read_text(), "xxx")

    def test_rename_and_new_file(self):
        """A move out of core still needs the original path and a new file must be checked."""
        self.git("mv", "septic/main.py", "README.md")
        (self.root / "added.py").write_text("new")
        paths = release.changed_since("HEAD").split(b"\0")
        for name in (b"septic/main.py", b"README.md", b"septic/added.py"):
            self.assertIn(name, paths)
        self.assertIsNone(checks.snapshot("HEAD"))
