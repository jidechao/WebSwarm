"""Search mode implementations for WebSwarm (atom, deep, entity_collect, wide)."""

from webswarm.engine.modes.atom import run_atom_node
from webswarm.engine.modes.deep import run_deep_node
from webswarm.engine.modes.entity_collect import run_entity_collect_node
from webswarm.engine.modes.wide import run_wide_node

__all__ = [
    "run_atom_node",
    "run_deep_node",
    "run_entity_collect_node",
    "run_wide_node",
]
