"""Deterministic, opt-in Narrative DNA composition. No storage or LLM calls."""
from dataclasses import dataclass
from typing import Mapping, Sequence

AXES = frozenset(("genre", "style", "world", "tradition", "mythology", "belief",
                  "martial", "relationship", "power", "structure", "atmosphere"))
# These are mutually exclusive only when two modules set different values.
SINGLE_AXES = frozenset(("world", "structure"))

@dataclass(frozen=True)
class Module:
    uid: str
    axis: str
    instructions: str
    attributes: tuple[tuple[str, str], ...] = ()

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
    """Compile selected modules; conflicting exclusive values require explicit choice."""
    choices = choices or {}
    seen = set()
    values = {}
    conflicts = []
    instructions = []
    sources = []
    for module in modules:
        if module.uid in seen:
            conflicts.append("duplicate module: " + module.uid)
            continue
        seen.add(module.uid)
        if module.axis not in AXES:
            conflicts.append("unknown axis: " + module.axis)
            continue
        if not module.instructions.strip():
            conflicts.append("empty module: " + module.uid)
            continue
        rejected = False
        for key, value in module.attributes:
            if key not in SINGLE_AXES:
                continue
            chosen = choices.get(key)
            if chosen is not None and chosen != value:
                rejected = True
                break
            previous = values.get(key)
            if previous is not None and previous != value:
                conflicts.append("conflicting " + key + ": " + previous + " / " + value)
            values[key] = value
        if not rejected:
            instructions.append(module.instructions)
            sources.append(module.uid)
    if author_guide.strip():
        instructions.append(author_guide)
        sources.append("author_guide")
    return Composition(tuple(instructions), tuple(sources), tuple(conflicts))
