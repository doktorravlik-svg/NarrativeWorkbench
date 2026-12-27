# Narrative styles and module selection (phase 1)

Sampling profiles in novelforge_runtime/profiles.py control provider parameters;
they are not narrative styles. This pure policy is not wired to generation or UI.

| Style | Required | Recommended |
| --- | --- | --- |
| novel | context_inspector, continuity | timeline, plot_threads, character_arcs, mentions |
| descriptive | context_inspector | continuity, voice, pacing |
| co_writer | context_inspector, continuity | timeline, plot_threads, character_arcs |
| rp | context_inspector | continuity, timeline |
| analysis | context_inspector, continuity | timeline, mentions, plot_threads, character_arcs |
| revision | context_inspector, continuity | voice, pacing, mentions |

Policy resolution order:
1. Validate style, known module IDs and boolean author preferences.
2. Explicit author opt-in enables optional available modules.
3. Required modules override an explicit disable for the selected style.
4. Missing required modules make the selection not ready; do not silently continue or install.
5. Recommended modules remain suggestions; they are never implicitly enabled.
6. Optional unavailable modules are not enabled.
7. Core authorization and Canon rules cannot be overridden by any module policy.

Availability is host-supplied. This resolver does not load or run modules, perform ACL checks,
change database state, or enforce generation blocking. The caller must enforce readiness.
The proposed narrative styles are separate from actual provider sampling profiles and must be
mapped explicitly when integration is added. Author-only continuity must not be injected into RP/POV context.
