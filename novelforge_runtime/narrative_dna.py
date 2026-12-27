"""Deterministic, opt-in Narrative DNA composition. No storage or LLM calls."""
from dataclasses import dataclass
from typing import Mapping, Sequence

AXES = frozenset(("genre", "style", "world", "tradition", "mythology", "belief",
                  "martial", "relationship", "power", "structure", "atmosphere"))
SINGLE_AXES = frozenset(("world", "structure"))
# Rendering order: broad guidance first, higher-priority guidance last.
# This is a stable ordering contract, not a security boundary or LLM guarantee.
PRIORITY = {"genre": 60, "tradition": 50, "mythology": 50, "belief": 50,
            "world": 55, "martial": 55, "relationship": 55, "power": 55,
            "structure": 58, "atmosphere": 58, "style": 65}

@dataclass(frozen=True)
class Facet:
    key: str
    value: str
    instructions: str

@dataclass(frozen=True)
class Module:
    uid: str
    axis: str
    instructions: str
    attributes: tuple[tuple[str, str], ...] = ()
    facets: tuple[Facet, ...] = ()

@dataclass(frozen=True)
class Composition:
    instructions: tuple[str, ...]
    source_map: tuple[str, ...]
    conflicts: tuple[str, ...]

    @property
    def ready(self) -> bool:
        return not self.conflicts

def compose(modules: Sequence[Module], author_guide: str = "",
            choices: Mapping[str, str] | None = None) -> Composition:
    """Compile selected modules; facet choices suppress only the losing facet.

    Legacy module-level exclusive choices still exclude a whole legacy module.
    Never pass a non-ready composition to generation.
    """
    choices = dict(choices or {})
    seen = set()
    values = {}
    conflicts = set()
    instructions = []
    sources = []
    valid = []
    offered = {}
    for module in modules:
        if module.uid in seen:
            conflicts.add("duplicate module: " + module.uid)
            continue
        seen.add(module.uid)
        if module.axis not in AXES:
            conflicts.add("unknown axis: " + module.axis)
            continue
        if not module.uid.strip() or not module.instructions.strip():
            conflicts.add("empty module: " + module.uid)
            continue
        keys = set()
        for key, value in module.attributes:
            if key in SINGLE_AXES:
                offered.setdefault(key, set()).add(value)
        for facet in module.facets:
            if not facet.key or not facet.value or not facet.instructions.strip() or facet.key in keys:
                conflicts.add("invalid facet: " + module.uid + "/" + facet.key)
            keys.add(facet.key)
            offered.setdefault(facet.key, set()).add(facet.value)
        valid.append(module)
    for key, value in choices.items():
        if value not in offered.get(key, set()):
            conflicts.add("invalid choice: " + key + "=" + value)
    for module in sorted(valid, key=lambda m: (PRIORITY[m.axis], m.uid)):
        rejected = False
        for key, value in module.attributes:
            if key not in SINGLE_AXES:
                continue
            chosen = choices.get(key)
            if chosen in offered.get(key, ()) and chosen != value:
                rejected = True
                break
            previous = values.get(key)
            if previous is not None and previous != value:
                conflicts.add("conflicting " + key)
            values[key] = value
        if rejected:
            continue
        instructions.append(module.instructions)
        sources.append(module.uid)
        for facet in sorted(module.facets, key=lambda f: (f.key, f.value)):
            chosen = choices.get(facet.key)
            if chosen in offered.get(facet.key, ()) and chosen != facet.value:
                continue
            previous = values.get(facet.key)
            if previous is not None and previous != facet.value:
                conflicts.add("conflicting " + facet.key)
            values[facet.key] = facet.value
            instructions.append(facet.instructions)
            sources.append(module.uid + "#" + facet.key)
    if author_guide.strip():
        instructions.append(author_guide)
        sources.append("author_guide")
    return Composition(tuple(instructions), tuple(sources), tuple(sorted(conflicts)))
