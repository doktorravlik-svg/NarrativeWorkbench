"""Static regression guards for the Block C authoring utilities and UI wiring."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "novelforge_runtime" / "web"
LOCALES = WEB / "locales"


class BlockCAuthoringUtilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lore = (WEB / "modules" / "lore.js").read_text(encoding="utf-8")
        cls.agents = (WEB / "modules" / "agents.js").read_text(encoding="utf-8")
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.server = (ROOT / "novelforge_runtime" / "web.py").read_text(encoding="utf-8")

    def test_offline_lore_name_generator_is_wired(self):
        for style in ("neutral", "slavic", "nordic", "elvish", "scifi"):
            self.assertIn(style + ":", self.lore)
        self.assertIn("function generateLoreName()", self.lore)
        self.assertIn('id="loreGenerateName"', self.html)
        self.assertIn('generateNameBtn.onclick = generateLoreName', self.lore)

    def test_dormant_audit_uses_ordered_scene_provenance(self):
        self.assertIn('"/api/hierarchy?branch_uid="', self.lore)
        self.assertIn("hierarchyPayload?.hierarchy?.scenes", self.lore)
        self.assertIn("ref.scene_uid", self.lore)
        self.assertIn("recentSceneIds", self.lore)
        self.assertIn("navigator.lore.audit.dormantHeader", self.lore)

    def test_verified_backup_endpoint_is_connected_to_both_buttons(self):
        self.assertIn('parsed.path == "/api/backup/download"', self.server)
        self.assertIn("async function downloadVerifiedProjectBackup()", self.app)
        self.assertIn('fetch("/api/backup/download"', self.app)
        self.assertIn('$("projectMenuBackup")?.addEventListener("click"', self.app)
        self.assertIn('$("downloadBackup")?.addEventListener("click"', self.app)

    def test_author_voice_drift_check_is_report_only_and_uses_saved_sample(self):
        self.assertIn("startAuthorVoiceDriftCheck()", self.agents)
        self.assertIn("getAuthorVoiceSample", self.agents)
        self.assertIn('$("agentRole").value = "line_editor"', self.agents)
        self.assertIn("do not rewrite or modify the Candidate", self.agents)
        self.assertIn('id="checkAuthorVoiceDrift"', self.html)
        self.assertIn("getAuthorVoiceSample:projectAuthorVoiceSample", self.app)

    def test_all_eight_locales_have_new_ui_strings(self):
        for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
            data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
            self.assertTrue(data["app"]["backup"].get("creating"), code)
            self.assertTrue(data["navigator"]["lore"]["entityForm"].get("nameGenerated"), code)
            self.assertTrue(data["navigator"]["lore"]["audit"].get("dormantHeader"), code)
            self.assertTrue(data["agents"]["voiceDrift"].get("button"), code)


if __name__ == "__main__":
    unittest.main()
