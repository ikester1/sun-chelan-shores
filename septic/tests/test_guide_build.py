"""Exercise guide updates and delivery checks in a disposable guide directory."""

import importlib.util
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

TOOL = Path(__file__).resolve().parents[2] / "tools/guides/build_guides.py"
if not TOOL.is_file():
    raise unittest.SkipTest("Guide tools require the infrastructure checkout")
spec = importlib.util.spec_from_file_location("guide_tool", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
HOA = "hoa-system-operating-manual.pdf"
GUEST = "guest-handout.pdf"


class GuideBuildTests(unittest.TestCase):
    # Isolate the manifest, preview, renderer and all reader files from the checkout.
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for name, path in dict(
            ROOT=root,
            BUILD=root / "build",
            READERS=root / "guides",
            MANIFEST=root / "manifest.json",
            PREVIEW=root / "build/preview/guides",
        ).items():
            override = patch.object(tool, name, path)
            override.start()
            self.addCleanup(override.stop)
        tool.READERS.mkdir()
        self.inputs = {name: {"source": "original"} for name in (*tool.INPUTS, tool.SHARED_PDF)}
        rows = {}
        for name, inputs in self.inputs.items():
            pdf = tool.READERS / name
            pdf.write_bytes(b"%PDF-original")
            rows[name] = {"inputs": inputs, "sha256": tool.checksum(pdf)}
        tool.MANIFEST.write_text(json.dumps({"guides": rows}))
        self.original = tool.MANIFEST.read_bytes()
        self.inserts = root / "notebook/inserts.md"
        self.inserts.parent.mkdir()
        self.inserts.write_text("original")
        self.household = root / "notebook" / tool.HOUSEHOLD
        self.complete = root / "notebook" / tool.COMPLETE
        self.assemble = Mock(side_effect=self.print_notebook)
        # The fake PDFs exercise the real build transaction without a local font installation.
        for override in (
            patch.object(tool, "NOTEBOOK_INPUTS", ("notebook/inserts.md",)),
            patch.dict(
                "sys.modules", {"build_notebook_proof": SimpleNamespace(assemble=self.assemble)}
            ),
        ):
            override.start()
            self.addCleanup(override.stop)
        self.args = SimpleNamespace(
            scope="hoa", preview=False, kicad_cli="unused", writer_cli="unused"
        )

    # Make the staged guide bytes and changed inserts visible in the test output.
    def print_notebook(self, readers: dict[str, bytes], household: Path, complete: Path) -> None:
        household.write_bytes(readers[HOA] + self.inserts.read_bytes())
        complete.write_bytes(household.read_bytes() + readers[tool.SHARED_PDF])

    # Simulate a real renderer creating only the requested PDFs.
    def render(self, names, stage, args):
        for name in names:
            (stage / name).write_bytes(b"%PDF-rebuilt")

    # Keep the gate and filesystem real, replacing only external tools and the input tree.
    def run_build(self, renderer=None):
        with (
            patch.object(tool, "sources", return_value=self.inputs),
            patch.object(tool, "render", side_effect=renderer or self.render) as render,
            patch("importlib.metadata.version", return_value="test"),
            patch("tools.generate_controller_timing.generate"),
        ):
            tool.build(self.args)
            return render

    # The default update selects one modified source and leaves all other readers intact.
    def test_changed_build_and_repeat(self):
        self.inputs[HOA]["source"] = "new"
        self.args.scope = "changed"
        with patch.object(tool, "reference_current", return_value=True):
            render = self.run_build()
            self.assertEqual(render.call_args.args[0], {HOA})
            self.run_build().assert_not_called()
        self.assemble.assert_called_once()
        self.assertEqual(set(self.assemble.call_args.args[0]), tool.NOTEBOOK_GUIDES)
        self.assertEqual(self.household.read_bytes(), b"%PDF-rebuiltoriginal")
        files, stale = tool.verify(tool.read_manifest(), self.inputs, complete=True)
        self.assertEqual(stale, [])
        self.assertEqual(files[HOA], b"%PDF-rebuilt")
        self.assertEqual(files[GUEST], b"%PDF-original")
        self.assertEqual(
            tool.read_manifest()["guides"][tool.SHARED_PDF],
            json.loads(self.original)["guides"][tool.SHARED_PDF],
        )

    # A shared-system update cannot remove or refresh unrelated septic entries.
    def test_shared_build_preserves_septic(self):
        self.args.scope = "shared"
        self.inputs[tool.SHARED_PDF]["source"] = "new"
        self.run_build()
        self.assertEqual(self.complete.read_bytes(), b"%PDF-originaloriginal%PDF-rebuilt")
        self.assertEqual((tool.READERS / tool.SHARED_PDF).read_bytes(), b"%PDF-rebuilt")
        self.assertEqual(
            tool.read_manifest()["guides"][HOA], json.loads(self.original)["guides"][HOA]
        )

    def test_print_only_inputs_and_damage(self) -> None:
        """Repair inserts, a damaged notebook or a missing section with no guide renderer."""
        self.args.scope = "changed"
        with patch.object(tool, "reference_current", return_value=True):
            self.run_build().assert_not_called()
            for edit, message in (
                (lambda: self.inserts.write_text("edited"), "build inputs changed"),
                (lambda: self.complete.write_bytes(b"old"), "PDF missing or checksum differs"),
                (self.household.unlink, "PDF missing or checksum differs"),
            ):
                edit()
                with (
                    patch.object(tool, "sources", return_value=self.inputs),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    tool.check_publications("changed")
                self.run_build().assert_not_called()
                self.assertEqual(self.complete.read_bytes(), b"%PDF-originaledited%PDF-original")
                self.assertEqual(self.household.read_bytes(), b"%PDF-originaledited")

    def test_preview_notebook_is_separate(self) -> None:
        """Use staged pages for a combined preview without promoting any of them."""
        self.args.scope = "changed"
        self.args.preview = True
        self.inputs[HOA]["source"] = "draft"
        with patch.object(tool, "reference_current", return_value=True):
            self.run_build()
        proof = tool.PREVIEW.parent / "notebook" / tool.COMPLETE
        self.assertEqual(proof.read_bytes(), b"%PDF-rebuiltoriginal%PDF-original")
        self.assertFalse(self.complete.exists())
        self.assertEqual(tool.MANIFEST.read_bytes(), self.original)

    def test_notebook_failure_keeps_previous_edition(self) -> None:
        """A bad table of contents must not leave a new manual beside the old notebook."""
        self.run_build()
        files = (self.complete, self.household, tool.READERS / HOA, tool.MANIFEST)
        old = [path.read_bytes() for path in files]
        self.inserts.write_text("changed")
        self.assemble.side_effect = ValueError("index mismatch")
        with self.assertRaisesRegex(ValueError, "index mismatch"):
            self.run_build()
        self.assertEqual([path.read_bytes() for path in files], old)

    def test_trade_updates_and_monitor_exclusion(self) -> None:
        """Rebuild on either trade change but keep the optional monitor guides separate."""
        self.args.scope = "service"
        with patch.object(tool.subprocess, "check_output", return_value="10.0.6"):
            self.run_build()
        members = self.assemble.call_args.args[0]
        for name in tool.TRADE:
            self.assertEqual(members[name], b"%PDF-rebuilt")
        self.args.scope = "monitor"
        self.run_build()
        self.assemble.assert_called_once()

    # A clean full build needs all six reader PDFs and a separate internal reference.
    def test_clean_septic_build_and_preview_include_maintainer(self):
        self.args.scope = "septic"
        self.inputs.pop(tool.SHARED_PDF)
        for name in self.inputs:
            (tool.READERS / name).unlink()
        with patch.object(tool.subprocess, "check_output", return_value="10.0.6"):
            self.run_build()
        self.assertEqual((tool.BUILD / "guides" / tool.MAINTAINER).read_bytes(), b"%PDF-rebuilt")
        self.assertFalse((tool.READERS / tool.MAINTAINER).exists())
        self.assertEqual(set(tool.read_manifest()["guides"]), set(tool.INPUTS) | {tool.SHARED_PDF})
        self.args.preview = True
        self.run_build()
        self.assertEqual(
            {p.name for p in tool.PREVIEW.iterdir()}, set(tool.INPUTS) | {tool.MAINTAINER}
        )

    # A preview never changes any inputs to a normal package.
    def test_preview_is_isolated(self):
        self.args.preview = True
        self.inputs[HOA]["source"] = "draft"
        self.run_build()
        self.assertEqual((tool.PREVIEW / HOA).read_bytes(), b"%PDF-rebuilt")
        self.assertEqual((tool.READERS / HOA).read_bytes(), b"%PDF-original")
        self.assertEqual(tool.MANIFEST.read_bytes(), self.original)

    # Narrow builds must reject stale sources and tampered reader copies before rendering.
    def test_scoped_build_rejects_omitted_changes(self):
        for self.args.scope in ("service", "monitor"):
            self.inputs[GUEST]["source"] = "changed"
            with self.assertRaisesRegex(ValueError, "guest-handout.pdf: build inputs changed"):
                self.run_build()
            self.inputs[GUEST]["source"] = "original"
        (tool.READERS / GUEST).write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "checksum differs"):
            self.run_build()
        self.assertEqual(tool.MANIFEST.read_bytes(), self.original)

    # A missing output, changed source or renderer failure must preserve reader copies.
    def test_failed_build_preserves_previous_edition(self):
        def change(names, stage, args):
            self.render(names, stage, args)
            self.inputs[HOA] = {"source": "changed while rendering"}

        with (
            patch.object(tool, "sources", side_effect=lambda scope: self.inputs.copy()),
            patch.object(tool, "render", side_effect=change),
        ):
            with self.assertRaisesRegex(ValueError, "changed during the build"):
                tool.build(self.args)
        with self.assertRaisesRegex(ValueError, "did not produce a PDF"):
            self.run_build(lambda *args: None)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_build(subprocess.CalledProcessError(1, "renderer"))
        self.assertEqual(tool.MANIFEST.read_bytes(), self.original)
        self.assertEqual((tool.READERS / HOA).read_bytes(), b"%PDF-original")

    # A locked manifest after a successful PDF swap must roll the PDF back too.
    def test_manifest_failure_rolls_back(self):
        replace = Path.replace

        def locked(path, target):
            if target == tool.MANIFEST:
                raise PermissionError("locked")
            return replace(path, target)

        with (
            patch.object(Path, "replace", locked),
            self.assertRaisesRegex(PermissionError, "locked"),
        ):
            self.run_build()
        self.assertEqual(tool.MANIFEST.read_bytes(), self.original)
        self.assertEqual((tool.READERS / HOA).read_bytes(), b"%PDF-original")

        self.assertFalse(self.household.exists())
        self.assertFalse(self.complete.exists())

    # Allow stale text only for the named Windows review mode, never a mismatched PDF.
    def test_delivery_fails_closed(self):
        with patch.object(tool, "sources", return_value=self.inputs):
            self.inputs[HOA]["source"] = "unbuilt"
            with self.assertRaisesRegex(ValueError, "build inputs changed"):
                tool.reader_files()
            self.assertEqual(tool.reader_files(allow_stale=True)[1], [HOA])
            (tool.READERS / "draft.pdf").write_bytes(b"%PDF-draft")
            with self.assertRaisesRegex(ValueError, "unexpected guide"):
                tool.reader_files(allow_stale=True)
            (tool.READERS / HOA).write_bytes(b"%PDF-unchecked")
            with self.assertRaisesRegex(ValueError, "checksum differs"):
                tool.reader_files(allow_stale=True)

    # Monitor edits can reuse the verified schematic without invoking KiCad.
    def test_monitor_uses_retained_evidence(self):
        tool.BUILD.mkdir()
        (tool.BUILD / "schematic-build.json").write_text("{}")
        self.args.scope = "monitor"
        with patch.object(tool.subprocess, "run") as run:
            tool.render(tool.MONITOR_GUIDES, tool.BUILD, self.args)
        self.assertIn("--monitor-only", run.call_args.args[0])
