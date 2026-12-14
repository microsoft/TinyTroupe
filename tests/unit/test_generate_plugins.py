"""Offline tests for the release drift gate; no Git, installed CLIs or model required."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from generate_plugins import CATALOGS, ROOT, SKILL_ASSETS, ROLES, synchronize


class ReleaseGateTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=ROOT, prefix=".plugin-gate-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copyfile(ROOT / name, self.root / name)
        for _, skills in ROLES.values():
            for name in skills:
                for resource in ("SKILL.md", *SKILL_ASSETS.get(name, ())):
                    path = Path(".agents/skills", name, resource)
                    (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / path, self.root / path)

    def test_check_reports_all_drift_without_repairing_it(self):
        synchronize(self.root, check=False)
        root = self.root / "plugins/tinytroupe-study"
        helper = root / "skills/migrate-model-config/scripts/migrate.py"
        helper.write_bytes(b"edited release copy")
        (root / "obsolete").touch()
        (self.root / CATALOGS[2]).unlink()
        diagnostics = io.StringIO()
        with contextlib.redirect_stderr(diagnostics):
            self.assertFalse(synchronize(self.root, check=True))
        for name in (str(CATALOGS[2]), "scripts/migrate.py", "obsolete"):
            self.assertIn(name, diagnostics.getvalue())
        self.assertEqual(helper.read_bytes(), b"edited release copy")
        self.assertTrue((root / "obsolete").exists())
        self.assertFalse((self.root / CATALOGS[2]).exists())
        synchronize(self.root, check=False)
        self.assertTrue(synchronize(self.root, check=True))

    def test_unknown_canonical_file_is_never_shipped(self):
        path = self.root / ".agents/skills/maintainer-status/local-notes.txt"
        path.write_text("not reviewed for distribution")
        with self.assertRaisesRegex(ValueError, "unexpected.*local-notes"):
            synchronize(self.root, check=False)
        self.assertFalse((self.root / "plugins").exists())

    def test_python_prerelease_change_invalidates_shipped_versions(self):
        synchronize(self.root, check=False)
        (self.root / "pyproject.toml").write_text('[project]\nversion = "1.2.3rc4"\n', encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(synchronize(self.root, check=True))
        synchronize(self.root, check=False)
        self.assertEqual(json.loads((self.root / CATALOGS[0]).read_bytes())["plugins"][0]["version"], "1.2.3-rc.4")
        for manifest in (self.root / "plugins").rglob("plugin.json"):
            self.assertEqual(json.loads(manifest.read_bytes())["version"], "1.2.3-rc.4")


if __name__ == "__main__":
    unittest.main()
