"""Contract module tests: port map, MPEG-TS validation, address rules, guard."""

import pytest

from camstream.contract import (
    TS_DATAGRAM_SIZE,
    TS_PACKET_SIZE,
    ContractError,
    check_total_bitrate,
    is_mpegts_payload,
    is_private_ipv4,
    media_ports,
)


class TestMediaPorts:
    def test_stable_sorted_assignment(self):
        # insertion order must not matter: the rule sorts ids
        a = media_ports(["thermal", "go2", "t1"], base=1234)
        b = media_ports(["t1", "go2", "thermal"], base=1234)
        assert a == b == {"go2": 1234, "t1": 1235, "thermal": 1236}

    def test_deduplicates_ids(self):
        assert media_ports(["a", "a", "b"], base=10) == {"a": 10, "b": 11}

    def test_overrides_win(self):
        ports = media_ports(["a", "b"], base=1234, overrides={"b": 9999})
        assert ports == {"a": 1234, "b": 9999}

    def test_collision_raises(self):
        with pytest.raises(ContractError, match="collision"):
            media_ports(["a", "b"], base=1234, overrides={"b": 1234})

    def test_datagram_size_constant(self):
        assert TS_DATAGRAM_SIZE == 1316
        assert TS_PACKET_SIZE == 188


class TestMpegtsPayload:
    def test_valid_packets(self):
        packet = bytes([0x47]) + bytes(TS_PACKET_SIZE - 1)
        assert is_mpegts_payload(packet * 7)

    def test_empty_rejected(self):
        assert not is_mpegts_payload(b"")

    def test_partial_packet_rejected(self):
        assert not is_mpegts_payload(bytes([0x47]) + bytes(100))

    def test_bad_sync_rejected(self):
        packet = bytes([0x00]) + bytes(TS_PACKET_SIZE - 1)
        assert not is_mpegts_payload(packet * 7)


class TestPrivateIpv4:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("192.168.1.50", True),
            ("10.0.0.1", True),
            ("172.16.0.9", True),
            ("127.0.0.1", True),
            ("8.8.8.8", False),
            ("::1", False),  # contract: IPv4 only
            ("not-an-ip", False),
            ("", False),
        ],
    )
    def test_cases(self, text, expected):
        assert is_private_ipv4(text) is expected


class TestBitrateGuard:
    def test_within_budget(self):
        ok, total, msg = check_total_bitrate([3000, 1000], max_mbps=24)
        assert ok and total == 4.0 and "4.0" in msg

    def test_over_budget(self):
        ok, total, msg = check_total_bitrate([3000, 3000, 3000, 3000], max_mbps=10)
        assert not ok and total == 12.0 and "OVER BUDGET" in msg

    def test_unknown_bitrates_reported_and_excluded(self):
        ok, total, msg = check_total_bitrate([3000, None, None], max_mbps=24)
        assert ok and total == 3.0 and "2 source(s) with unknown bitrate" in msg

    def test_all_unknown(self):
        ok, total, msg = check_total_bitrate([None, None], max_mbps=24)
        assert ok and total is None and "no known-bitrate" in msg
