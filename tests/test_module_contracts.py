import unittest

from novelforge_runtime.module_contracts import (
    AnalysisFinding,
    AnalysisSnapshot,
    EvidenceRef,
    validate_findings,
)


class ModuleContractTests(unittest.TestCase):
    def test_authorized_finding_is_accepted(self):
        evidence = EvidenceRef("scene-1", "rev-1")
        snapshot = AnalysisSnapshot("branch-1", 3, (evidence,))
        findings = (AnalysisFinding("continuity.location", "warning", "Check location", (evidence,)),)
        self.assertEqual(validate_findings(snapshot, findings), findings)

    def test_unauthorized_and_stale_evidence_fail_closed(self):
        evidence = EvidenceRef("scene-1", "rev-1")
        snapshot = AnalysisSnapshot("branch-1", 3, (evidence,))
        for bad in (EvidenceRef("secret", "rev-1"), EvidenceRef("scene-1", "rev-2")):
            finding = AnalysisFinding("continuity.location", "warning", "Check", (bad,))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_findings(snapshot, (finding,))

    def test_empty_evidence_duplicate_identity_and_invalid_version_rejected(self):
        evidence = EvidenceRef("scene-1", "rev-1")
        with self.assertRaises(ValueError):
            AnalysisFinding("rule", "warning", "Check", ())
        with self.assertRaises(ValueError):
            AnalysisSnapshot("branch", 1, (evidence, evidence))
        for version in (-1, True):
            with self.assertRaises(ValueError):
                AnalysisSnapshot("branch", version, ())
        with self.assertRaises(ValueError):
            EvidenceRef("", "rev-1")


if __name__ == "__main__":
    unittest.main()
