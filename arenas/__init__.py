"""Arena modules. Each implements the Arena interface in base.py.

Register new arenas in REGISTRY so the API/SPA can discover them.
"""
from .gladiator import GladiatorArena

REGISTRY = {
    GladiatorArena.id: GladiatorArena,
}


def get_arena(arena_id: str):
    if arena_id not in REGISTRY:
        raise KeyError(f"unknown arena: {arena_id!r}")
    return REGISTRY[arena_id]()
