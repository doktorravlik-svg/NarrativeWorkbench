# Optional narrative modules: phase 1

This is an internal, standard-library-only contract for future read-only analyzers.
It does not enable plugin discovery, execute third-party code, or change context assembly.

## Boundary

- The host authenticates the request and applies branch, lifecycle and POV/ACL policy.
- Only host-authorized, revision-specific evidence may enter an AnalysisSnapshot.
- Findings must cite one or more authorized evidence references. Unknown or stale revisions fail closed.
- Findings are advisory. They cannot change Canon, Draft, Ledger, permissions or database state.
- A state version is an optimistic concurrency fence, not a substitute for evidence revisions.
- The caller must recheck the current branch version before publishing results.
- An in-process Python protocol is not a security sandbox. Do not load untrusted plugins in-process.
- No automatic fallback or error suppression is introduced by this phase.

## First candidates

Continuity lint and context inspection should be evaluated first. Timeline, mentions,
plot threads and character arcs remain separate candidates. Graph, voice, pacing,
travel and lexicon are optional research or later modules.

## Next integration gate

Implement a host-owned snapshot builder only after auditing existing context/ACL APIs.
Add integration tests for POV, missing POV, author-only facts, stale revisions, fork isolation,
module failure, disabled module and no database writes. Do not pass raw unrestricted records.
