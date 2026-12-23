import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from doneproof.cli import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.art = self.dir / "artifact.md"
        self.art.write_text("# 报告\n\n## 做什么\n够长够长的正文。\n", encoding="utf-8")
        self.specfile = self.dir / "done.json"
        self._write_spec()

    def _write_spec(self, checks=None, stage="digest"):
        self.specfile.write_text(
            json.dumps(
                {
                    "stage": stage,
                    "checks": checks
                    or [
                        {"id": "exists", "kind": "exists", "path": "artifact.md"},
                        {
                            "id": "long",
                            "kind": "min_chars",
                            "path": "artifact.md",
                            "value": 10,
                        },
                        {
                            "id": "section",
                            "kind": "require_sections",
                            "path": "artifact.md",
                            "value": ["## 做什么"],
                        },
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def _main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def _marker(self):
        return self.dir / ".doneproof" / "digest.json"

    # --- check -----------------------------------------------------------
    def test_check_pass(self):
        code, out = self._main("check", str(self.specfile))
        self.assertEqual(code, 0)
        self.assertIn("PASS", out)

    def test_check_fail_exit1(self):
        self.art.write_text("", encoding="utf-8")
        self._write_spec(
            [{"id": "long", "kind": "min_chars", "path": "artifact.md", "value": 100}]
        )
        code, out = self._main("check", str(self.specfile))
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out)

    def test_check_bad_spec_exit2(self):
        self.specfile.write_text('{"stage":"s"}', encoding="utf-8")
        code, _ = self._main("check", str(self.specfile))
        self.assertEqual(code, 2)

    # --- seal ------------------------------------------------------------
    def test_seal_then_status_valid(self):
        code, _ = self._main("seal", str(self.specfile), "--allow-live")
        self.assertEqual(code, 0)
        marker = json.loads(self._marker().read_text(encoding="utf-8"))
        self.assertEqual(marker["stage"], "digest")
        self.assertIn("artifact.md", marker["artifacts"])
        self.assertEqual(len(marker["artifacts"]["artifact.md"]["sha256"]), 64)
        code, _ = self._main("status", str(self.specfile))
        self.assertEqual(code, 0)

    def test_seal_failure_writes_no_marker(self):
        self.art.write_text("", encoding="utf-8")
        self._write_spec(
            [{"id": "long", "kind": "min_chars", "path": "artifact.md", "value": 100}]
        )
        code, _ = self._main("seal", str(self.specfile), "--allow-live")
        self.assertEqual(code, 2)
        self.assertFalse(self._marker().exists())

    def test_seal_refuses_live_write(self):
        future = time.time() + 30
        os.utime(self.art, (future, future))
        code, out = self._main("seal", str(self.specfile))
        self.assertEqual(code, 3)
        self.assertIn("artifact.md", out)
        self.assertFalse(self._marker().exists())

    def test_seal_allow_live_bypasses(self):
        future = time.time() + 30
        os.utime(self.art, (future, future))
        code, _ = self._main("seal", str(self.specfile), "--allow-live")
        self.assertEqual(code, 0)
        self.assertTrue(self._marker().exists())

    # --- status 漂移 -----------------------------------------------------
    def test_status_absent(self):
        code, out = self._main("status", str(self.specfile))
        self.assertEqual(code, 4)
        self.assertIn("absent", out)

    def test_status_stale_after_artifact_edit(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self.art.write_text("# 报告\n\n## 做什么\n被改过了。\n", encoding="utf-8")
        code, out = self._main("status", str(self.specfile))
        self.assertEqual(code, 4)
        self.assertIn("artifact-drift:artifact.md", out)

    def test_status_stale_after_artifact_delete(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self.art.unlink()
        code, out = self._main("status", str(self.specfile))
        self.assertEqual(code, 4)
        self.assertIn("artifact-missing", out)

    def test_status_stale_after_spec_edit(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self._write_spec([{"id": "exists", "kind": "exists", "path": "artifact.md"}])
        code, out = self._main("status", str(self.specfile))
        self.assertEqual(code, 4)
        self.assertIn("spec-changed", out)

    def test_status_stale_on_corrupt_marker(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self._marker().write_text("not json", encoding="utf-8")
        code, out = self._main("status", str(self.specfile))
        self.assertEqual(code, 4)
        self.assertIn("损坏", out)

    def test_reseal_restores_valid(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self.art.write_text("# 报告\n\n## 做什么\n新内容。\n", encoding="utf-8")
        self.assertEqual(self._main("status", str(self.specfile))[0], 4)
        self.assertEqual(self._main("seal", str(self.specfile), "--allow-live")[0], 0)
        self.assertEqual(self._main("status", str(self.specfile))[0], 0)

    # --- reset -----------------------------------------------------------
    def test_reset(self):
        self._main("seal", str(self.specfile), "--allow-live")
        self.assertEqual(self._main("reset", str(self.specfile))[0], 0)
        self.assertFalse(self._marker().exists())
        code, out = self._main("reset", str(self.specfile))
        self.assertEqual(code, 0)
        self.assertIn("nothing", out)

    def test_quiet_status_prints_nothing(self):
        self._main("seal", str(self.specfile), "--allow-live")
        code, out = self._main("status", str(self.specfile), "--quiet")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "")


if __name__ == "__main__":
    unittest.main()
