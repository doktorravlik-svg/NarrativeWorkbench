from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LocalAcceptanceLauncherTests(unittest.TestCase):
    def test_launcher_modes_and_goto_targets(self):
        source = (ROOT / "tools" / "run_local_acceptance.bat").read_text(encoding="utf-8")
        labels = set(re.findall(r"(?im)^:([a-z0-9_]+)[ \t]*$", source))
        targets = re.findall(r"(?im)(?:^|[ \t])goto[ \t]+([a-z0-9_]+)", source)
        self.assertFalse(set(targets) - labels)
        for mode, label in (("quick", "offline_quick"), ("full", "offline_full"), ("live", "live"), ("st", "st")):
            self.assertIn(f'if /i "%MODE%"=="{mode}" goto {label}', source)

    def test_default_is_offline_live_is_opt_in(self):
        source = (ROOT / "tools" / "run_local_acceptance.bat").read_text(encoding="utf-8")
        self.assertIn('if not defined MODE set "MODE=full"', source)
        self.assertIn("--suite full --live-generation", source)
        self.assertNotIn("--live-generation", source.split(":offline_full", 1)[1].split(":live", 1)[0])

    def test_timestamped_console_and_smoke_logs(self):
        source = (ROOT / "tools" / "run_local_acceptance.bat").read_text(encoding="utf-8")
        self.assertIn("logs\\local-acceptance\\%STAMP%", source)
        self.assertIn('set "NF_SMOKE_LOG_DIR=%RUNLOG%"', source)
        self.assertIn('> "%RUNLOG%\\console.log" 2>&1', source)

    def test_st_requires_disposable_checkout_and_existing_confirmation_gate(self):
        source = (ROOT / "tools" / "run_local_acceptance.bat").read_text(encoding="utf-8")
        self.assertIn("disposable patched SillyTavern checkout", source)
        self.assertIn('call tools\\run_local_st_kobold_smoke.bat st "%STROOT%"', source)
        smoke = (ROOT / "tools" / "run_local_st_kobold_smoke.bat").read_text(encoding="utf-8")
        self.assertIn("NF_CONFIRM_DISPOSABLE_ST", smoke)


if __name__ == "__main__":
    unittest.main()
