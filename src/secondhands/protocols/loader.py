"""Load the protocol JSON files that ship with the package."""

import json
from functools import cache
from pathlib import Path

from .schema import Protocol, ProtocolError

PROTOCOL_DIR = Path(__file__).resolve().parent


@cache
def _load_all():
    protocols = {}
    for path in sorted(PROTOCOL_DIR.glob("*.json")):
        protocol = Protocol.from_dict(json.loads(path.read_text(encoding="utf-8")))
        if protocol.id != path.stem:
            raise ProtocolError(f"Protocol id {protocol.id!r} must match file name {path.name}")
        protocols[protocol.id] = protocol
    return protocols


def list_protocols():
    return [_load_all()[key] for key in sorted(_load_all())]


def load(protocol_id, overrides=None):
    if not isinstance(protocol_id, str) or protocol_id not in _load_all():
        raise ProtocolError("Unknown protocol")
    return _load_all()[protocol_id].with_overrides(overrides)
