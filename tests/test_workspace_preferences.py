"""Behavioral tests for persisted Navigator disclosure preferences."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipIf(NODE is None, "node not installed")
class WorkspacePreferenceTests(unittest.TestCase):
    def test_navigator_disclosure_preferences_round_trip_and_validate(self):
        source = ROOT / "novelforge_runtime" / "web" / "modules" / "state.js"
        with tempfile.TemporaryDirectory(prefix="nf-ui-prefs-") as tmp:
            root = Path(tmp)
            (root / "state.mjs").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            script = root / "test.mjs"
            script.write_text(r'''
import assert from "node:assert/strict";
import { normalizeUIPreferences, readUIPreferences, writeUIPreferences } from "./state.mjs";

class MemoryStorage {
  value = null;
  getItem() { return this.value; }
  setItem(_key, value) { this.value = value; }
}
const raw = normalizeUIPreferences({
  navSections: {
    documentsPanel: true,
    quickIdeaInboxPanel: false,
    "bad key": true,
    forged: "yes",
    ["x".repeat(100)]: true
  }
});
assert.deepEqual(raw.navSections, {
  documentsPanel: true,
  quickIdeaInboxPanel: false
});
const storage = new MemoryStorage();
writeUIPreferences(storage, "test", {
  navSections: { documentsPanel: true, exportPanel: false }
});
const restored = readUIPreferences(storage, "test");
assert.deepEqual(restored.navSections, {
  documentsPanel: true,
  exportPanel: false
});
assert.deepEqual(readUIPreferences(new MemoryStorage(), "empty").navSections, {});
''', encoding="utf-8")
            result = subprocess.run([NODE, str(script)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
