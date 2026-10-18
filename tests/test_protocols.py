import pytest

from secondhands.protocols import Protocol, ProtocolError, list_protocols, load


def test_shipped_protocol_matches_the_contract_shape():
    protocols = list_protocols()
    assert [p.id for p in protocols] == ["5xsts"]
    shape = protocols[0].to_dict()
    assert shape["name"] == "Five-times sit-to-stand"
    assert shape["version"] == "draft-1" and shape["draft"] is True
    assert shape["target_reps"] == 5 and shape["timing"] == "Cue to fifth stand"
    assert isinstance(shape["instructions"], list) and shape["instructions"]
    assert isinstance(shape["thresholds"], dict)


def test_overrides_validate_and_are_recorded():
    protocol = load("5xsts", {"confirm_ms": 400})
    assert protocol.thresholds["confirm_ms"] == 400
    assert protocol.overrides == {"confirm_ms": 400}
    with pytest.raises(ProtocolError, match="Unknown thresholds"):
        load("5xsts", {"bogus": 1})
    with pytest.raises(ProtocolError, match="between"):
        load("5xsts", {"confirm_ms": -1})
    with pytest.raises(ProtocolError, match="finite"):
        load("5xsts", {"stand_enter": float("inf")})
    with pytest.raises(ProtocolError, match="stand_exit"):
        load("5xsts", {"stand_exit": 0.9})
    with pytest.raises(ProtocolError, match="Unknown protocol"):
        load("cs-30")
    with pytest.raises(ProtocolError, match="overrides"):
        load("5xsts", [1, 2])


def test_missing_threshold_and_bad_fields_are_rejected():
    data = load("5xsts").to_dict()
    del data["thresholds"]["max_gap_ms"]
    with pytest.raises(ProtocolError, match="Missing thresholds: max_gap_ms"):
        Protocol.from_dict(data)
    data = load("5xsts").to_dict()
    data["target_reps"] = 0
    with pytest.raises(ProtocolError, match="target_reps"):
        Protocol.from_dict(data)
    data = load("5xsts").to_dict()
    data["draft"] = "yes"
    with pytest.raises(ProtocolError, match="draft"):
        Protocol.from_dict(data)
