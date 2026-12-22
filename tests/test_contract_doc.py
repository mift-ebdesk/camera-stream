"""CONTRACT.md v2 vs implementation: the port-map example must stay truthful."""

import re
from pathlib import Path

from camstream.contract import media_ports

DOC = Path(__file__).resolve().parents[1] / "docs" / "CONTRACT.md"


def test_port_map_example_matches_implementation():
    text = DOC.read_text(encoding="utf-8")
    match = re.search(r"go2=(\d+), t1=(\d+), thermal=(\d+)", text)
    assert match, "CONTRACT.md port-map example line not found"
    go2, t1, thermal = match.groups()
    actual = media_ports(["thermal", "go2", "t1"], base=1234)
    assert actual == {"go2": int(go2), "t1": int(t1), "thermal": int(thermal)}


def test_doc_mentions_sorted_rule_and_viewers():
    text = DOC.read_text(encoding="utf-8").lower()
    assert "sorted" in text
    assert "read-only viewers" in text
    assert "pkt_size=1316" in text
