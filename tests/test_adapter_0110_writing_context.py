"""P1.7-D bounded manuscript-aware Context Builder tests."""
import os, sqlite3, tempfile, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from novelforge_adapter import Adapter, StorageError, SCHEMA_VERSION, ADAPTER_RELEASE
from novelforge_adapter.context import _stable_context_key

REGISTRY={"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{"item.owner":"mutable"}}

def setup():
    f=tempfile.NamedTemporaryFile(suffix=".db",delete=False); f.close()
    a=Adapter(f.name,REGISTRY)
    a.ensure_branch("parent","story-1","chat-parent")
    c=a.db.conn
    c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",("p1","story-1","Project","","{}",1,1))
    c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",("b1","p1",None,"Book",0,"planned","{}",1,1))
    c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("ch1","b1",None,1,0,"Chapter","planned",None,None,None,"{}",1,1))
    c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              ("sc1","ch1",1,1,"Scene One","planned","pov-a","loc-a","Day 1","{}",1,1))
    c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              ("sc0","ch1",2,0,"Scene Before","accepted","pov-a","loc-a","Day 1","{}",1,1))
    c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              ("sc2","ch1",3,2,"Scene After","planned","pov-b","loc-b","Day 2","{}",1,1))
    from novelforge_adapter.placement_backfill import initialize_branch_placements
    initialize_branch_placements(a.db, "parent")
    c.commit()
    return a,f.name

def close(a,p):
    a.close()
    for suffix in ("","-wal","-shm"):
        try: os.unlink(p+suffix)
        except OSError: pass

def test_novel_context_selects_relevant_manuscript_data():
    a,p=setup()
    try:
        c=a.db.conn
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,outline_text,updated_at) VALUES(?,?,?,?,?)",
                  ("parent","chapter","ch1","Chapter goal: reveal the hidden alliance.",2))
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,status,outline_text,updated_at) VALUES(?,?,?,?,?,?)",
                  ("parent","scene","sc1","drafting","Scene goal: confront the courier.",2))
        c.execute("INSERT INTO writing_scene_notes VALUES(?,?,?,?,?,?,?,?,?)",
                  ("n1","parent","sc1","continuity","The courier has a broken left hand.",0,"active",2,2))
        note_policy = a.inspect_source_policy("parent", "scene_note", "n1")
        a.set_source_policy(
            "parent", "scene_note", "n1", visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=note_policy["source_hash"])
        c.execute("INSERT INTO writing_scene_beats VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  ("b1","parent","sc1",0,"turn","The courier refuses the offer.",0,"planned","active",2,2))
        c.commit()
        plan = {"pattern": "sequel",
                "scene": {"goal": "Recover the ledger", "conflict": "The courier refuses",
                          "disaster": "The ledger is destroyed"},
                "sequel": {"reaction": "Shock", "dilemma": "Expose the ally",
                           "decision": "Confront the ally"},
                "value_shift": {"from_value": "Trust", "to_value": "Betrayal",
                                "direction": "negative", "rationale": "The evidence is destroyed"}}
        a.save_scene_structure("parent", "sc1", plan, a.get_state_version("parent"))
        a.save_character_arc("parent", "pov-a", {
            "ghost": "fear", "lie": "I must work alone", "truth": "Trust is possible",
            "want": "Safety", "need": "Belonging"
        }, a.get_state_version("parent"))
        # Every authoring source is explicitly classified; the context builder
        # must not infer access merely because the source is attached to the target.
        for kind, uid in (("scene_outline", "sc1"), ("chapter_outline", "ch1"),
                          ("scene_structure", "sc1"), ("scene_beat", "b1"),
                          ("character_arc", "pov-a")):
            policy = a.inspect_source_policy("parent", kind, uid)
            a.set_source_policy(
                "parent", kind, uid, visibility="character",
                epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
                expected_revision=0, expected_source_hash=policy["source_hash"])
        invalid_version = a.get_state_version("parent")
        try:
            a.save_scene_structure("parent", "sc1", {"pattern": "flashback"}, invalid_version)
        except StorageError:
            pass
        else:
            raise AssertionError("unsupported Scene/Sequel pattern must be rejected")
        assert a.get_state_version("parent") == invalid_version, "invalid pattern must not mutate branch state"
        pack=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000)
        assert not pack["fail_closed"]
        values=[x.get("now_value","") for x in pack["blocks"]]
        assert any("Scene goal: confront the courier." in x for x in values)
        assert any("Chapter goal: reveal the hidden alliance." in x for x in values)
        assert any("broken left hand" in x for x in values)
        scene_structure_block = next(x for x in pack["blocks"] if x["rec_type"] == "writing_scene_structure")
        assert "Recover the ledger" in scene_structure_block["now_value"], "Scene / Sequel plan must be available to the writer as planning context"
        assert '"pattern": "sequel"' in scene_structure_block["now_value"], "Scene/Sequel pattern must be included in generation context"
        assert not any("The courier refuses the offer." in x for x in values), "beats are opt-in"
        arc_block = next(x for x in pack["blocks"] if x["rec_type"] == "writing_character_arc")
        assert "I must work alone" in arc_block["now_value"]
        assert any(x["reason"]=="bounded_previous_current_next_scene_index" for x in pack["source_map"])
        assert pack["writing_context"] is True and pack["writing"]["scene_uid"]=="sc1"
        target_block=next(x for x in pack["blocks"] if x["rec_type"]=="writing_target")
        assert '"branch_status": "drafting"' in target_block["now_value"]
        neighbor_block=next(x for x in pack["blocks"] if x["rec_type"]=="writing_scene_index")
        assert '"status": "drafting"' in neighbor_block["now_value"]
        pack_beats=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                           budget=3000,include_beats=True)
        assert any("The courier refuses the offer." in x.get("now_value","") for x in pack_beats["blocks"])
    finally: close(a,p)


def test_context_drops_unclassified_outline_structure_arc_and_beats():
    a,p=setup()
    try:
        a.save_writing_outline("parent", "scene", "sc1", "Unclassified outline",
                               a.get_state_version("parent"))
        a.save_scene_structure("parent", "sc1", {
            "pattern": "sequel",
            "scene": {"goal": "Unclassified structure", "conflict": "Conflict", "disaster": "Disaster"},
            "sequel": {"reaction": "Reaction", "dilemma": "Dilemma", "decision": "Decision"},
            "value_shift": {"from_value": "Trust", "to_value": "Doubt",
                            "direction": "negative", "rationale": "Evidence"}
        }, a.get_state_version("parent"))
        a.save_character_arc("parent", "pov-a", {
            "ghost": "Unclassified arc", "lie": "", "truth": "", "want": "", "need": ""
        }, a.get_state_version("parent"))
        beat = a.add_scene_beat(
            "parent", "sc1", "turn", "Unclassified beat", a.get_state_version("parent"))
        pack = a.build_writing_context(
            "parent", "pov-a", ["pov-a"], object_type="scene", object_uid="sc1",
            budget=3000, include_beats=True)
        values = [item.get("now_value", "") for item in pack["blocks"]]
        for hidden in ("Unclassified outline", "Unclassified structure",
                       "Unclassified arc", "Unclassified beat"):
            assert not any(hidden in value for value in values), hidden
        assert (beat["beat_uid"], "source_policy_denied_or_stale") in pack["dropped"]
    finally:
        close(a,p)

def _put_context_summary_projection(adapter, target_type, target_uid, summary_kind, summary_text, source=None):
    if source is None:
        draft = adapter.create_draft(
            "parent", target_type, target_uid, "Accepted source for " + target_uid,
            adapter.get_state_version("parent"), reason="context summary source")
        accepted = adapter.accept_draft(
            "parent", target_type, target_uid, draft["draft_uid"],
            adapter.get_state_version("parent"), reason="accept context summary source")
        source = accepted["draft"]
    policy_kind = "scene_draft" if target_type == "scene" else "chapter_draft"
    policy = adapter.inspect_source_policy("parent", policy_kind, source["draft_uid"])
    if policy and not policy["classified"]:
        adapter.set_source_policy(
            "parent", policy_kind, source["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=policy["source_hash"])
    adapter.put_summary_projection(
        "parent", target_type, target_uid, summary_kind, source["draft_uid"],
        source["content_hash"], adapter.get_state_version("parent"), summary_text)
    return source


def test_summary_projection_is_injected_into_novel_context_and_prefers_detailed():
    a,p=setup()
    try:
        scene_source = _put_context_summary_projection(a, "scene", "sc1", "one_line", "ONE-LINE SCENE SUMMARY")
        _put_context_summary_projection(a, "scene", "sc1", "detailed", "DETAILED SCENE SUMMARY", source=scene_source)
        _put_context_summary_projection(a, "chapter", "ch1", "one_line", "CHAPTER ONE-LINE SUMMARY")
        pack=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000)
        summaries=[x for x in pack["blocks"] if x["rec_type"]=="scene_summary_projection"]
        chapters=[x for x in pack["blocks"] if x["rec_type"]=="chapter_summary_projection"]
        assert len(summaries)==1 and summaries[0]["now_value"]=="DETAILED SCENE SUMMARY"
        assert len(chapters)==1 and chapters[0]["now_value"]=="CHAPTER ONE-LINE SUMMARY"
        scene_projection = a.get_summary_projection("parent", "scene", "sc1", "detailed", pov_char="pov-a", participants=["pov-a"])
        assert len(scene_projection) == 1
        assert any(x["reason"]=="accepted_text_summary_projection"
                   and x["source_id"]==scene_projection[0]["summary_uid"] for x in pack["source_map"])
    finally: close(a,p)



def test_summary_projection_getter_requires_explicit_pov_authorization():
    a,p=setup()
    try:
        source = _put_context_summary_projection(
            a, "scene", "sc1", "detailed", "POV-RESTRICTED SUMMARY")
        assert a.get_summary_projection("parent", "scene", "sc1", "detailed") == []
        authorized = a.get_summary_projection(
            "parent", "scene", "sc1", "detailed", pov_char="pov-a", participants=["pov-a"])
        assert len(authorized) == 1
        assert authorized[0]["source_draft_uid"] == source["draft_uid"]
        assert a.get_summary_projection(
            "parent", "scene", "sc1", "detailed", pov_char="pov-b", participants=["pov-b"]) == []
    finally:
        close(a,p)

def test_summary_projection_can_join_callers_atomic_transaction():
    a,p=setup()
    try:
        source = _put_context_summary_projection(
            a, "scene", "sc1", "one_line", "INITIAL SUMMARY")
        a.db.begin()
        result = a.put_summary_projection(
            "parent", "scene", "sc1", "one_line", source["draft_uid"],
            source["content_hash"], a.get_state_version("parent"),
            "TRANSACTIONAL SUMMARY", transaction_open=True)
        assert a.db.conn.in_transaction, "summary helper unexpectedly committed caller transaction"
        assert result["status"] == "ready"
        a.db.rollback()
        visible = a.get_summary_projection("parent", "scene", "sc1", "one_line", pov_char="pov-a", participants=["pov-a"])
        assert len(visible) == 1 and visible[0]["summary_text"] == "INITIAL SUMMARY"
    finally: close(a,p)


def test_summary_projection_is_filtered_when_l4_contains_hidden_knowledge():
    a,p=setup()
    try:
        _put_context_summary_projection(
            a, "scene", "sc1", "detailed",
            "The hidden passphrase is Moonwell and Bob knows it.")
        a.db.exec(
            "INSERT INTO ledger (record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,"
            "was_value,now_value,cause,certainty,known_by,content_hash) "
            "VALUES(?,?,?,?,?,'immutable',NULL,?,?, 'certain',?,?)",
            ("hidden-secret","parent","test|hidden-secret","secret","secret.test",
             "Moonwell is the secret passphrase","ACL test",__import__("json").dumps(["pov-b"]),
             "hash-hidden-secret"))
        base=a.build_context("parent","pov-a",["pov-a"],budget=3000)
        assert base["hidden_knowledge"] is True
        pack=a.build_writing_context(
            "parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000)
        assert not any("Moonwell" in x.get("now_value","") for x in pack["blocks"])
        assert ("sc1:summary", "pov_filtered_summary") in pack["dropped"]
    finally: close(a,p)


def test_stale_summary_projection_is_not_injected_into_novel_context():
    a,p=setup()
    try:
        _put_context_summary_projection(a, "scene", "sc1", "detailed", "STALE SUMMARY MUST NOT APPEAR")
        replacement=a.create_draft(
            "parent", "scene", "sc1", "Replacement accepted source",
            a.get_state_version("parent"), reason="replace accepted summary source")
        a.accept_draft(
            "parent", "scene", "sc1", replacement["draft_uid"],
            a.get_state_version("parent"), reason="replace accepted summary source")
        pack=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000)
        assert not any("STALE SUMMARY MUST NOT APPEAR" in x.get("now_value","") for x in pack["blocks"])
        stale=a.get_summary_projection("parent","scene","sc1","detailed",pov_char="pov-a",participants=["pov-a"])
        assert stale==[]
    finally: close(a,p)


def test_non_pov_init_cards_filter_agenda_and_motive_fields():
    a,p=setup()
    try:
        a.db.exec(
            "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,content_hash,payload,lifecycle_state) "
            "VALUES(?,?,?,?,?,?, 'active')",
            ("card-private","parent","character","pov-a","hash",
             '{"identity":"pov-a","agenda":"secret plan","motive":"revenge","secret":"hidden","private_note":"private","public":"visible","profile":{"public_detail":"kept","secret_motive":"nested secret","notes":[{"public":"kept too","hidden_agenda":"not for POV"}]}}'))
        a.db.commit()
        pack=a.build_writing_context("parent","pov-b",["pov-a","pov-b"],
            object_type="scene",object_uid="sc1",budget=3000)
        card=next(x for x in pack["blocks"] if x["rec_type"]=="init" and x["field_path"]=="character:pov-a")
        fields=__import__("json").loads(card["now_value"])
        assert fields=={"identity":"pov-a","public":"visible","profile":{"public_detail":"kept","notes":[{"public":"kept too"}]}}, fields
    finally: close(a,p)


def test_revision_injects_only_explicit_selected_draft():
    a,p=setup()
    try:
        d=a.create_draft("parent","scene","sc1","Full scene text that must be revised.",0)
        source_policy = a.inspect_source_policy("parent", "scene_draft", d["draft_uid"])
        a.set_source_policy(
            "parent", "scene_draft", d["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=source_policy["source_hash"])
        normal=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000)
        assert not any("Full scene text" in x.get("now_value","") for x in normal["blocks"])
        revision=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                         task="revision",selected_draft_uid=d["draft_uid"],budget=3000)
        assert not revision["fail_closed"]
        selected=[x for x in revision["blocks"] if x["rec_type"]=="selected_draft"]
        assert len(selected)==1 and selected[0]["now_value"]=="Full scene text that must be revised."
        assert any(x["reason"]=="explicitly_selected_revision_source" for x in revision["source_map"])
        invalid=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                        selected_draft_uid=d["draft_uid"],budget=3000)
        assert invalid["fail_closed"]
    finally: close(a,p)

def test_freeform_revision_injects_only_explicit_same_branch_draft():
    a,p=setup()
    try:
        document=a.create_freeform_document("parent",title="Short Story")
        version=a.get_state_version("parent")
        draft=a.create_freeform_draft("parent",document["document_uid"],
            "The original Freeform manuscript text.",version)
        source_policy = a.inspect_source_policy("parent", "freeform_draft", draft["draft_uid"])
        a.set_source_policy(
            "parent", "freeform_draft", draft["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=source_policy["source_hash"])
        normal=a.build_writing_context("parent","pov-a",["pov-a"],
            object_type="freeform",object_uid=document["document_uid"],budget=3000)
        assert not normal["fail_closed"]
        assert not any("original Freeform manuscript" in x.get("now_value","") for x in normal["blocks"])
        revision=a.build_writing_context("parent","pov-a",["pov-a"],
            object_type="freeform",object_uid=document["document_uid"],task="revision",
            selected_draft_uid=draft["draft_uid"],budget=3000)
        assert not revision["fail_closed"]
        selected=[x for x in revision["blocks"] if x["rec_type"]=="selected_draft"]
        assert len(selected)==1 and selected[0]["now_value"]=="The original Freeform manuscript text."
        assert revision["writing"]["object_type"]=="freeform"
        a.ensure_branch("child","story-1","chat-child",parent="parent")
        a.create_freeform_document("child",document_uid=document["document_uid"],title="Short Story")
        foreign=a.build_writing_context("child","pov-a",["pov-a"],
            object_type="freeform",object_uid=document["document_uid"],task="revision",
            selected_draft_uid=draft["draft_uid"],budget=3000)
        assert foreign["fail_closed"]
    finally: close(a,p)


def test_rp_has_no_unsolicited_manuscript_context_and_missing_outline_is_ok():
    a,p=setup()
    try:
        rp=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                   mode="rp",budget=1000)
        assert rp["writing_context"] is False and rp["writing"] is None
        novel=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=1000)
        assert not novel["fail_closed"]
        assert any(x["rec_type"]=="writing_target" for x in novel["blocks"])
    finally: close(a,p)

def test_rp_uses_requested_budget_without_manuscript_lookup():
    a,p=setup()
    try:
        captured={}
        def fake_context(branch_uid,pov_char,participants,budget,tokenizer=None):
            captured["budget"]=budget
            return {"blocks":[],"dropped":[],"est_tokens":0,"layers":{},"sources":[]}
        a.build_context=fake_context
        rp=a.build_writing_context("parent",mode="rp",budget=777)
        assert captured["budget"]==777
        assert rp["writing_context"] is False and rp["writing"] is None
        assert rp["est_tokens"]==0
    finally: close(a,p)

def test_scene_window_validation_fails_closed():
    a,p=setup()
    try:
        for value in (-1,4,1.5,"2"):
            failed=False
            try:
                a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",
                                        object_uid="sc1",scene_window=value)
            except StorageError:
                failed=True
            assert failed, "invalid scene_window must be rejected"
    finally: close(a,p)

def test_budget_fail_closed_for_required_revision_and_branch_scope():
    a,p=setup()
    try:
        d=a.create_draft("parent","scene","sc1","A"*1200,0)
        source_policy = a.inspect_source_policy("parent", "scene_draft", d["draft_uid"])
        a.set_source_policy(
            "parent", "scene_draft", d["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=source_policy["source_hash"])
        pack=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                     task="revision",selected_draft_uid=d["draft_uid"],budget=40)
        assert pack["fail_closed"] and "token budget" in pack["reason"]
        a.ensure_branch("child","story-1","chat-child",parent="parent")
        foreign=a.build_writing_context("child","pov-a",["pov-a"],object_type="scene",object_uid="sc1",
                                        task="revision",selected_draft_uid=d["draft_uid"],budget=3000)
        assert foreign["fail_closed"]
        invalid=a.build_writing_context("child","pov-a",["pov-a"],object_type="scene",object_uid="missing",budget=3000)
        assert invalid["fail_closed"]
    finally: close(a,p)

def test_kv_cache_deterministic_block_order():
    """Context blocks serialize static/lore first, dynamic/user last so the
    provider KV-cache prefix stays stable across generations of the same target."""
    a,p=setup()
    try:
        c=a.db.conn
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,outline_text,updated_at) VALUES(?,?,?,?,?)",
                  ("parent","chapter","ch1","Chapter goal: reveal the hidden alliance.",2))
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,status,outline_text,updated_at) VALUES(?,?,?,?,?,?)",
                  ("parent","scene","sc1","drafting","Scene goal: confront the courier.",2))
        c.execute("INSERT INTO writing_scene_notes VALUES(?,?,?,?,?,?,?,?,?)",
                  ("n1","parent","sc1","continuity","The courier has a broken left hand.",0,"active",2,2))
        note_policy = a.inspect_source_policy("parent", "scene_note", "n1")
        a.set_source_policy(
            "parent", "scene_note", "n1", visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=note_policy["source_hash"])
        c.execute("INSERT INTO writing_scene_beats VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  ("b1","parent","sc1",0,"turn","The courier refuses the offer.",0,"planned","active",2,2))
        c.commit()
        for kind, uid in (("scene_outline", "sc1"), ("scene_beat", "b1")):
            source_policy = a.inspect_source_policy("parent", kind, uid)
            a.set_source_policy(
                "parent", kind, uid, visibility="character",
                epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
                expected_revision=0, expected_source_hash=source_policy["source_hash"])
        pack=a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000,include_beats=True,include_notes=True)
        assert not pack["fail_closed"]
        order=[(x["rec_type"], x.get("field_path")) for x in pack["blocks"]]
        kv={"writing_scene_index":38,"writing_outline":50,"writing_beat":60,"writing_note":70,"writing_target":80,"writing_retrieval":100}
        keys=[kv.get(rt,900) for rt,_ in order]
        assert keys==sorted(keys), f"blocks not in KV order: {order}"
        # Static-ish lore/outline before the mutable target and user instruction.
        assert order.index(("writing_outline","scene_outline")) < order.index(("writing_target","scene"))
        assert order.index(("writing_note","continuity")) < order.index(("writing_target","scene"))
    finally: close(a,p)

def test_context_stable_sort_key_prefers_idempotency_over_random_record_uid():
    first = {"idempotency_key": "branch|character:chr_a|name|E1",
             "record_uid": "rec-aaaaaaaa"}
    later = {"idempotency_key": "branch|character:chr_b|name|E2",
             "record_uid": "rec-00000000"}
    self_sorted = sorted([later, first], key=_stable_context_key)
    assert [item["idempotency_key"] for item in self_sorted] == [
        "branch|character:chr_a|name|E1",
        "branch|character:chr_b|name|E2",
    ]


def test_kv_cache_deterministic_prompt_prefix():
    """Two calls to build the full prompt on the same DB snapshot must yield
    byte-identical stable prefix (system instructions + static context blocks).
    Only the user instruction / current-scene tail may differ if non-deterministic
    sources are involved, but the static prefix must be stable."""
    a, p = setup()
    try:
        c = a.db.conn
        # Add some static context (canon, lore, outline)
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,outline_text,updated_at) VALUES(?,?,?,?,?)",
                  ("parent","chapter","ch1","Chapter goal: reveal the hidden alliance.",2))
        c.execute("INSERT INTO writing_object_state(branch_uid,object_type,object_uid,status,outline_text,updated_at) VALUES(?,?,?,?,?,?)",
                  ("parent","scene","sc1","drafting","Scene goal: confront the courier.",2))
        c.execute("INSERT INTO writing_scene_notes VALUES(?,?,?,?,?,?,?,?,?)",
                  ("n1","parent","sc1","continuity","The courier has a broken left hand.",0,"active",2,2))
        note_policy = a.inspect_source_policy("parent", "scene_note", "n1")
        a.set_source_policy(
            "parent", "scene_note", "n1", visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=note_policy["source_hash"])
        c.execute("INSERT INTO writing_scene_beats VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  ("b1","parent","sc1",0,"turn","The courier refuses the offer.",0,"planned","active",2,2))
        c.commit()
        for kind, uid in (("scene_outline", "sc1"), ("scene_beat", "b1")):
            source_policy = a.inspect_source_policy("parent", kind, uid)
            a.set_source_policy(
                "parent", kind, uid, visibility="character",
                epistemic_role="character_belief", known_by=["pov-a"], actor="test-fixture",
                expected_revision=0, expected_source_hash=source_policy["source_hash"])

        # Build context twice on the same snapshot
        pack1 = a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000,include_beats=True,include_notes=True)
        pack2 = a.build_writing_context("parent","pov-a",["pov-a"],object_type="scene",object_uid="sc1",budget=3000,include_beats=True,include_notes=True)
        assert not pack1["fail_closed"]
        assert not pack2["fail_closed"]

        # Get the blocks and their text
        blocks1 = pack1["blocks"]
        blocks2 = pack2["blocks"]
        assert len(blocks1) == len(blocks2), "Block count must be stable"

        # Compare static-ish blocks (writing_outline, writing_note, writing_beat, writing_scene_index)
        # These should be byte-identical in text content (now_value)
        static_types = {"writing_outline", "writing_note", "writing_beat", "writing_scene_index", "writing_retrieval"}
        for b1, b2 in zip(blocks1, blocks2):
            assert b1["rec_type"] == b2["rec_type"], "Block type order must be stable"
            if b1["rec_type"] in static_types:
                assert b1["now_value"] == b2["now_value"], f"Static block {b1['rec_type']} now_value must be byte-identical: {str(b1['now_value'])[:100]} != {str(b2['now_value'])[:100]}"

        # Also test that _stable_context_key is used for tie-breaking
        # (already tested in test_context_stable_sort_key_prefers_idempotency_over_random_record_uid)

    finally:
        close(a, p)


if __name__=="__main__":
    test_novel_context_selects_relevant_manuscript_data()
    test_context_drops_unclassified_outline_structure_arc_and_beats()
    test_summary_projection_is_injected_into_novel_context_and_prefers_detailed()
    test_summary_projection_getter_requires_explicit_pov_authorization()
    test_summary_projection_can_join_callers_atomic_transaction()
    test_stale_summary_projection_is_not_injected_into_novel_context()
    test_summary_projection_is_filtered_when_l4_contains_hidden_knowledge()
    test_non_pov_init_cards_filter_agenda_and_motive_fields()
    test_revision_injects_only_explicit_selected_draft()
    test_freeform_revision_injects_only_explicit_same_branch_draft()
    test_rp_has_no_unsolicited_manuscript_context_and_missing_outline_is_ok()
    test_rp_uses_requested_budget_without_manuscript_lookup()
    test_scene_window_validation_fails_closed()
    test_budget_fail_closed_for_required_revision_and_branch_scope()
    test_kv_cache_deterministic_block_order()
    test_kv_cache_deterministic_prompt_prefix()
    test_context_stable_sort_key_prefers_idempotency_over_random_record_uid()
    print("All P1.7-D Writing Context tests passed.")

load_tests = __import__("helpers").make_load_tests()