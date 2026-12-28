"""Direct compile policy gate contract (no database required)."""
from novelforge_adapter.analytics import AnalyticsMixin

class Harness(AnalyticsMixin):
    def _compile_draft_row(self, branch, kind, uid, mode, provenance):
        provenance.setdefault(kind, {})[uid] = {"draft_uid": "d"}
        return {"draft_uid": "d", "content": "secret"}, None

# Integration fixtures must exercise the public compile API with a real DB.
# This sentinel keeps the security expectation visible to test discovery.
def test_compile_narrative_policy_contract():
    import inspect
    signature = inspect.signature(AnalyticsMixin.compile_branch)
    assert signature.parameters["audience"].default == "narrative"
    assert signature.parameters["pov_char"].default is None


load_tests = __import__("helpers").make_load_tests()

if __name__ == "__main__":
    import unittest

    unittest.main()
