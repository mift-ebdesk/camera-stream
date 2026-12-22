"""Protocol v2 unit tests: encode/decode, validation, event builders."""

import pytest

from camstream.control.protocol import (
    ProtocolCodes,
    ProtocolError,
    decode_command,
    encode_message,
    error_event,
    ready_event,
    status_event,
)


def test_encode_roundtrip_shape():
    wire = encode_message({"cmd": "select", "sources": ["t1"]})
    assert wire.endswith(b"\n")
    assert decode_command(wire.decode()) == {"cmd": "select", "sources": ["t1"]}


def test_unknown_command_rejected():
    with pytest.raises(ProtocolError, match="unknown cmd"):
        decode_command('{"cmd":"reboot"}')


def test_invalid_json_rejected():
    with pytest.raises(ProtocolError, match="invalid JSON"):
        decode_command("{not json")


def test_non_object_rejected():
    with pytest.raises(ProtocolError, match="JSON object"):
        decode_command("[1,2,3]")


def test_select_requires_sources_list():
    with pytest.raises(ProtocolError, match="non-empty 'sources'"):
        decode_command('{"cmd":"select"}')
    with pytest.raises(ProtocolError, match="non-empty strings"):
        decode_command('{"cmd":"select","sources":[""]}')
    with pytest.raises(ProtocolError, match="unique"):
        decode_command('{"cmd":"select","sources":["t1","t1"]}')


def test_event_builders():
    ready = ready_event(["go2"], "idle", {"go2": 1234})
    assert ready["ports"] == {"go2": 1234}
    status = status_event("streaming", ["go2"], {"go2": 1234}, {"go2": "streaming"})
    assert status["per_source"] == {"go2": "streaming"}
    error = error_event(ProtocolCodes.SOURCE_ERROR, "boom", source="thermal")
    assert error["source"] == "thermal" and error["code"] == "source_error"
    with pytest.raises(ValueError, match="unknown error code"):
        error_event("nope", "m")
