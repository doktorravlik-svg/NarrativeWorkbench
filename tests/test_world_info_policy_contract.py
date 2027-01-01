"""World Info host/Adapter ACL contract regressions."""

from novelforge_adapter.world_info import authorize_world_info_entry, world_info_source_digest


class FakeACL:
    def can_inject(self, record, pov, participants):
        known = record.get("known_by", [])
        return (not known or pov in known), "test"

    def can_narrate(self, record, pov):
        return record.get("visibility") != "author_only"


def _entry(visibility="character", role="character_belief", known_by=None):
    entry = {"uid": "lore-1", "content": "The courier knows the hidden route."}
    entry["host_revision"] = 1
    entry["source_policy"] = {
        "source_uid": "lore-1", "source_hash": world_info_source_digest(entry),
        "policy_revision": 1, "host_revision": "1",
        "visibility": visibility, "epistemic_role": role,
        "known_by": ["pov"] if known_by is None else known_by,
    }
    return entry


def test_world_info_requires_current_hash_bound_host_envelope():
    entry = _entry()
    assert authorize_world_info_entry(entry, FakeACL(), "pov", ["pov"])
    assert not authorize_world_info_entry({"uid": "legacy", "content": "unclassified"}, FakeACL(), "pov")
    entry["content"] = "Changed without policy update"
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")


def test_world_info_rejects_host_revision_mismatch():
    entry = _entry("character", "world_fact", [])
    entry["host_revision"] = 2
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")
    entry["host_revision"] = 1
    entry["source_policy"]["host_revision"] = "2"
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")


def test_world_info_author_only_and_unknown_policy_fail_closed():
    entry = _entry("author_only", "author_knowledge", [])
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")
    entry = _entry()
    entry["source_policy"]["epistemic_role"] = "future_unknown_role"
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")


def test_world_info_character_belief_requires_known_by_and_pov_match():
    assert not authorize_world_info_entry(_entry(known_by=[]), FakeACL(), "pov")
    entry = _entry(known_by=["other"])
    assert not authorize_world_info_entry(entry, FakeACL(), "pov")
    assert authorize_world_info_entry(entry, FakeACL(), "other")

def test_world_info_preserves_numeric_host_uids():
    entry = {"uid": 17, "content": "Numeric host identifier", "host_revision": 1}
    entry["source_policy"] = {
        "source_uid": 17, "source_hash": world_info_source_digest(entry),
        "policy_revision": 1, "host_revision": "1",
        "visibility": "character", "epistemic_role": "world_fact", "known_by": [],
    }
    assert authorize_world_info_entry(entry, FakeACL(), "pov")


def test_production_selection_never_activates_unauthorized_constant_or_keyword():
    from novelforge_adapter.world_info import select_authorized_world_info_entries
    public = _entry("character", "world_fact", [])
    public.update(constant=True, order=1)
    public["source_policy"]["source_hash"] = world_info_source_digest(public)
    private = _entry(known_by=["other"])
    private["uid"] = "private"
    private["source_policy"]["source_uid"] = "private"
    private["source_policy"]["source_hash"] = world_info_source_digest(private)
    private.update(constant=True, order=2, content="PRIVATE SENTINEL")
    private["source_policy"]["source_hash"] = world_info_source_digest(private)
    stale = _entry("character", "world_fact", [])
    stale.update(uid="stale", key=["trigger"], content="STALE SENTINEL", order=3)
    book = {"entries": [public, private, stale]}
    result = select_authorized_world_info_entries(book, ["trigger"], acl=FakeACL(), pov_uid="pov")
    assert [x["uid"] for x in result] == ["lore-1"]
    assert "SENTINEL" not in str(result)
    assert select_authorized_world_info_entries(book, ["trigger"], acl=FakeACL(), pov_uid=None) == []
    assert len(book["entries"]) == 3


load_tests = __import__("helpers").make_load_tests()

if __name__ == "__main__":
    import unittest

    unittest.main()
