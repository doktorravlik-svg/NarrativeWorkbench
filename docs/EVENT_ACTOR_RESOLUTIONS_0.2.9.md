# Event actor resolutions — Schema 0.2.9

## Why it exists

Events may name actors with ambiguous display references (for example two
entities normalized to the same name, or a nickname that matches more than one
character). The Impact preview reports such references as `ambiguous` instead
of guessing. The author can record one explicit decision per
`(branch, event, actor_ref)`; the decision is bound to the exact Event digest
and never applied silently after the Event changes.

## Storage and audit (Schema 0.2.9)

- `event_actor_resolutions` holds the current decision per
  `(branch_uid, event_uid, actor_ref)`: resolved entity UID, Event digest,
  monotonic `resolution_revision`, actor, timestamp and reason.
- `event_actor_resolution_audit` is append-only (`no_update` / `no_delete`
  triggers) and records every revision with expected/resulting branch
  versions, resolved entity, digest, actor and reason.
- `Adapter.set_event_actor_resolution(branch_uid, event_uid, actor_ref,
  entity_uid, *, reason, actor, expected_version)` validates branch ownership,
  Event lifecycle (`active`), actor membership, entity existence, reason and
  branch-version compare-and-swap, then increments the branch state version and
  writes both rows in one transaction.
- `Adapter.list_event_actor_resolutions(branch_uid, event_uid=None, *,
  pov_char=None, participants=None)` returns live freshness:
  `stale`/`staleness_reason` (`event_missing`, `event_inactive`,
  `event_changed`, `entity_missing`) and `applied`. In POV mode decisions bound
  to Events invisible to that POV are omitted generically (the L2 actor rule;
  omniscient mode sees all).
- `preview_cross_domain_impact` reports `actor_resolution` as `ambiguous`,
  `resolved` with `resolution_source: "author_explicit"`, or `ambiguous` with
  `author_resolution_stale: true` after the Event changed; resolved entities
  are included as `author_explicit` nodes only when the stored decision is
  fresh.

## HTTP routes (Stage 2B)

- `GET /api/event-actor-resolutions?branch_uid=...` returns
  `{"ok": true, "resolutions": [...]}`. Optional `event_uid` filters one Event;
  optional `pov_char` + comma-separated `participants` apply the POV filter
  (`participants` requires `pov_char`; empty segments are rejected).
- `POST /api/event-actor-resolutions` requires `branch_uid`, `event_uid`,
  `actor_ref`, `entity_uid`, `reason` (1..2000 characters), `actor` and
  `expected_version` (non-negative integer). It returns
  `{"ok": true, "resolution": {...}, "state_version": ...}`.
- Errors: 400 for malformed requests, 404 `NotFoundError` for an unknown Event,
  409 `VersionConflict` for a stale branch version, 422 `StorageError` for
  actor/entity/lifecycle validation failures.

## Tests

- `tests/test_schema_029_event_actor_resolutions.py`: schema upgrade from 0.2.8,
  CAS/audit/staleness/preview integration and POV context omission.
- `tests/test_event_actor_resolutions_http.py`: HTTP validation/roundtrip,
  append-only audit, staleness after Event edit, POV filtering (including
  omniscient), and the Impact preview `ambiguous → resolved → stale` roundtrip.
