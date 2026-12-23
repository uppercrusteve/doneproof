import json
import os
import tempfile
import unittest
from pathlib import Path

from doneproof import checks, spec as specmod


class SpecValidationTest(unittest.TestCase):
    def _write(self, obj) -> Path:
        d = Path(tempfile.mkdtemp())
        p = d / "s.json"
        p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return p

    def test_stage_required(self):
        with self.assertRaises(specmod.SpecError):
            specmod.load(
                self._write({"checks": [{"id": "a", "kind": "exists", "path": "x"}]})
            )

    def test_unknown_kind_rejected(self):
        with self.assertRaises(specmod.SpecError) as ctx:
            specmod.load(
                self._write({"stage": "s", "checks": [{"id": "a", "kind": "vibes"}]})
            )
        self.assertIn("未知 kind", str(ctx.exception))

    def test_duplicate_ids_rejected(self):
        with self.assertRaises(specmod.SpecError):
            specmod.load(
                self._write(
                    {
                        "stage": "s",
                        "checks": [
                            {"id": "a", "kind": "exists", "path": "x"},
                            {"id": "a", "kind": "exists", "path": "y"},
                        ],
                    }
                )
            )

    def test_min_chars_needs_int(self):
        with self.assertRaises(specmod.SpecError):
            specmod.load(
                self._write(
                    {
                        "stage": "s",
                        "checks": [
                            {
                                "id": "a",
                                "kind": "min_chars",
                                "path": "x",
                                "value": "600",
                            }
                        ],
                    }
                )
            )

    def test_stage_traversal_rejected(self):
        with self.assertRaises(specmod.SpecError):
            specmod.load(
                self._write(
                    {
                        "stage": "../etc",
                        "checks": [{"id": "a", "kind": "exists", "path": "x"}],
                    }
                )
            )

    def test_requires_at_least_one_path(self):
        p = self._write(
            {
                "stage": "s",
                "checks": [{"id": "a", "kind": "cmd_exit0", "cmd": ["true"]}],
            }
        )
        with self.assertRaises(specmod.SpecError) as ctx:
            specmod.load(p)
        self.assertIn("path", str(ctx.exception))

    def test_not_json(self):
        d = Path(tempfile.mkdtemp())
        p = d / "s.json"
        p.write_text("{oops", encoding="utf-8")
        with self.assertRaises(specmod.SpecError):
            specmod.load(p)

    def test_artifacts_deduped_in_order(self):
        p = self._write(
            {
                "stage": "s",
                "checks": [
                    {"id": "a", "kind": "exists", "path": "b.md"},
                    {"id": "b", "kind": "exists", "path": "a.md"},
                    {"id": "c", "kind": "exists", "path": "b.md"},
                ],
            }
        )
        self.assertEqual(specmod.load(p).artifacts(), ["b.md", "a.md"])


class CheckKindTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "doc.md").write_text(
            "# 标题\n\n## 做什么\n正文\n", encoding="utf-8"
        )

    def _run(self, kind, **kw):
        c = {"id": "c", "kind": kind, "path": "doc.md", **kw}
        return checks.KINDS[kind](c, self.dir)

    def test_exists_true_false(self):
        self.assertTrue(self._run("exists").ok)
        self.assertFalse(checks.k_exists({"id": "c", "path": "nope"}, self.dir).ok)

    def test_min_chars_boundary(self):
        self.assertTrue(self._run("min_chars", value=5).ok)
        self.assertFalse(self._run("min_chars", value=9999).ok)

    def test_contains(self):
        self.assertTrue(self._run("contains", value="标题").ok)
        self.assertFalse(self._run("contains", value="脚注").ok)

    def test_not_contains(self):
        self.assertFalse(self._run("not_contains", value="标题").ok)
        self.assertTrue(self._run("not_contains", value="TODO").ok)

    def test_require_sections(self):
        self.assertTrue(self._run("require_sections", value=["## 做什么"]).ok)
        self.assertFalse(
            self._run("require_sections", value=["## 做什么", "## 许可"]).ok
        )

    def test_regex_absent_catches_abs_path(self):
        r = self._run("regex_absent", value=r"[A-Za-z]:[\\/]")
        self.assertTrue(r.ok)
        (self.dir / "doc.md").write_text("见 D:/x/y", encoding="utf-8")
        self.assertFalse(self._run("regex_absent", value=r"[A-Za-z]:[\\/]").ok)

    def test_bad_regex_is_spec_error(self):
        with self.assertRaises(checks.SpecError):
            self._run("regex_absent", value="[")

    def test_cmd_exit0(self):
        import sys

        ok = checks.k_cmd_exit0(
            {"id": "c", "cmd": [sys.executable, "-c", "raise SystemExit(0)"]}, self.dir
        )
        bad = checks.k_cmd_exit0(
            {"id": "c", "cmd": [sys.executable, "-c", "raise SystemExit(3)"]}, self.dir
        )
        self.assertTrue(ok.ok)
        self.assertFalse(bad.ok)
        self.assertIn("3", bad.detail)

    def test_cmd_missing_binary(self):
        r = checks.k_cmd_exit0(
            {"id": "c", "cmd": ["definitely-not-a-binary-xyz"]}, self.dir
        )
        self.assertFalse(r.ok)
        self.assertIn("不存在", r.detail)


if __name__ == "__main__":
    unittest.main()
