"""Pure module-selection policy for author-selected narrative styles.

Separate from sampling profiles. No plugin loading, installation or authorization.
"""
from dataclasses import dataclass
from typing import Mapping

MODULE_IDS = frozenset({
    "context_inspector", "continuity", "timeline", "mentions", "plot_threads",
    "character_arcs", "voice", "pacing", "travel", "lexicon", "graph_analysis",
})


@dataclass(frozen=True)
class StyleModulePolicy:
    required: frozenset[str] = frozenset()
    recommended: frozenset[str] = frozenset()

    def __post_init__(self):
        if type(self.required) is not frozenset or type(self.recommended) is not frozenset:
            raise TypeError("Policy sets must be immutable")
        if (self.required | self.recommended) - MODULE_IDS:
            raise ValueError("Unknown module")
        if self.required & self.recommended:
            raise ValueError("Required and recommended modules must be disjoint")


STYLE_POLICIES = {
    "novel": StyleModulePolicy(
        frozenset({"context_inspector", "continuity"}),
        frozenset({"timeline", "plot_threads", "character_arcs", "mentions"}),
    ),
    "descriptive": StyleModulePolicy(
        frozenset({"context_inspector"}),
        frozenset({"continuity", "voice", "pacing"}),
    ),
    "co_writer": StyleModulePolicy(
        frozenset({"context_inspector", "continuity"}),
        frozenset({"timeline", "plot_threads", "character_arcs"}),
    ),
    "rp": StyleModulePolicy(
        frozenset({"context_inspector"}),
        frozenset({"continuity", "timeline"}),
    ),
    "analysis": StyleModulePolicy(
        frozenset({"context_inspector", "continuity"}),
        frozenset({"timeline", "mentions", "plot_threads", "character_arcs"}),
    ),
    "revision": StyleModulePolicy(
        frozenset({"context_inspector", "continuity"}),
        frozenset({"voice", "pacing", "mentions"}),
    ),
}


@dataclass(frozen=True)
class ModuleSelection:
    enabled: frozenset[str]
    recommended: frozenset[str]
    missing_required: frozenset[str]

    @property
    def ready(self) -> bool:
        return not self.missing_required


def resolve_modules(
    style: str,
    author_preferences: Mapping[str, bool],
    available: frozenset[str],
) -> ModuleSelection:
    """Required wins over explicit disable; unavailable required blocks execution.

    Unspecified optional modules default off. Recommendations are suggestions only.
    """
    if style not in STYLE_POLICIES:
        raise ValueError("Unknown narrative style")
    if not isinstance(author_preferences, Mapping):
        raise TypeError("Author preferences must be a mapping")
    if type(available) is not frozenset:
        raise TypeError("Availability must be immutable")
    if set(author_preferences) - MODULE_IDS or available - MODULE_IDS:
        raise ValueError("Unknown module")
    if any(type(value) is not bool for value in author_preferences.values()):
        raise TypeError("Module preferences must be boolean")
    policy = STYLE_POLICIES[style]
    requested = frozenset(key for key, value in author_preferences.items() if value)
    enabled = (requested | policy.required) & available
    return ModuleSelection(
        enabled=enabled,
        recommended=policy.recommended - enabled,
        missing_required=policy.required - available,
    )
