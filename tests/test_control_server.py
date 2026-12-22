"""Control server tests with a dummy engine (no GStreamer needed).

Covers: ready + port map advertisement, select lifecycle, viewer/controller
roles, auth, unknown sources, idle grace + cancel.
"""

import socket
import threading
import time

import pytest

from camstream.control import ControlClient, ControlRequestError, ControlServer
from camstream.runtime.tx_runtime import TxRuntime
from camstream.spec import ResolvedDest, SourceSpec

PORT_BASE = 15550


class DummyHandle:
    def __init__(self, name):
        self.name = name
        self.running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def status(self):
        return {
            "name": self.name,
            "state": "running" if self.running else "exited",
            "exit_code": None,
            "stats": {"frame": 0, "fps": 30.0},
            "stderr_tail": [],
            "argv": [],
        }

    def wait(self, timeout=None):
        return 0


class DummyEngine:
    name = "dummy"

    def build_tx_source(self, source, resolved, destinations, broadcast=False):
        return DummyHandle(f"tx:{source.id}")


def _runtime():
    sources = [SourceSpec(id="t1", type="test"), SourceSpec(id="t2", type="test")]
    return TxRuntime(
        DummyEngine(),
        sources,
        {},
        {"t1": PORT_BASE + 1, "t2": PORT_BASE + 2},
        [ResolvedDest(ip="127.0.0.1")],
    )


@pytest.fixture
def server_factory():
    servers = []

    def make(runtime, token=None, idle_timeout=5.0):
        server = ControlServer(
            "127.0.0.1",
            PORT_BASE,
            runtime,
            token=token,
            idle_timeout=idle_timeout,
        )
        server.start()
        servers.append(server)
        return server

    yield make
    for server in servers:
        server.stop()


class TestLifecycle:
    def test_ready_advertises_port_map(self, server_factory):
        server = server_factory(_runtime())
        client = ControlClient("127.0.0.1", PORT_BASE)
        ready = client.connect()
        assert ready["sources"] == ["t1", "t2"]
        assert ready["ports"] == {"t1": PORT_BASE + 1, "t2": PORT_BASE + 2}
        assert ready["state"] == "idle"
        client.close()

    def test_select_start_stop_and_status(self, server_factory):
        runtime = _runtime()
        server_factory(runtime)
        client = ControlClient("127.0.0.1", PORT_BASE)
        client.connect()
        status = client.select(["t1"])
        assert status["state"] == "streaming"
        assert status["active"] == ["t1"]
        assert status["per_source"]["t1"] == "streaming"
        assert runtime.active_ids() == ["t1"]
        status = client.select(["t2"])  # switch sources
        assert status["active"] == ["t2"]
        assert runtime.active_ids() == ["t2"]
        client.send_stop()
        assert runtime.active_ids() == []
        client.close()

    def test_unknown_source_is_source_unavailable(self, server_factory):
        server_factory(_runtime())
        client = ControlClient("127.0.0.1", PORT_BASE)
        client.connect()
        with pytest.raises(ControlRequestError, match="source_unavailable"):
            client.select(["ghost"])
        # error events do not close the connection: retry immediately
        with pytest.raises(ControlRequestError, match="source_unavailable"):
            client.select(["ghost2"])
        client.close()

    def test_viewer_can_status_but_not_select(self, server_factory):
        server_factory(_runtime())
        controller = ControlClient("127.0.0.1", PORT_BASE)
        controller.connect()
        controller.select(["t1"])

        viewer = ControlClient("127.0.0.1", PORT_BASE)
        viewer.connect()
        with pytest.raises(ControlRequestError, match="busy"):
            viewer.select(["t2"])
        # the connection stays open as a read-only viewer
        status = viewer.status()
        assert status["active"] == ["t1"]
        assert viewer.ping()["event"] == "pong"
        viewer.close()
        controller.close()

    def test_auth_token_required_and_wrong_token_closes(self):
        runtime = _runtime()
        server = ControlServer(
            "127.0.0.1", PORT_BASE, runtime, token="sekrit", idle_timeout=5.0
        )
        server.start()
        try:
            client = ControlClient("127.0.0.1", PORT_BASE)
            client.connect()
            with pytest.raises(ControlRequestError, match="unauthorized"):
                client.status()  # no hello yet
            client.close()

            bad = ControlClient("127.0.0.1", PORT_BASE)
            bad.connect()
            with pytest.raises(ControlRequestError, match="unauthorized"):
                bad.hello("wrong")
            bad.close()

            good = ControlClient("127.0.0.1", PORT_BASE)
            good.connect()
            assert good.hello("sekrit")["event"] == "pong"
            assert good.status()["state"] == "idle"
            good.close()
        finally:
            server.stop()


class TestIdleGrace:
    def test_controller_disconnect_stops_after_timeout(self, server_factory):
        runtime = _runtime()
        server_factory(runtime, idle_timeout=0.6)
        client = ControlClient("127.0.0.1", PORT_BASE)
        client.connect()
        client.select(["t1"])
        assert runtime.active_ids() == ["t1"]
        client.close()  # controller leaves, streams active
        time.sleep(1.2)
        assert runtime.active_ids() == []

    def test_reconnect_cancels_grace(self, server_factory):
        runtime = _runtime()
        server = server_factory(runtime, idle_timeout=0.8)
        first = ControlClient("127.0.0.1", PORT_BASE)
        first.connect()
        first.select(["t1"])
        first.close()

        # FIN processing is asynchronous: wait until the server has actually
        # freed the controller slot (otherwise the new select races the old
        # disconnect and could get `busy`)
        deadline = time.monotonic() + 1.0
        while server.controller_connected() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not server.controller_connected()

        second = ControlClient("127.0.0.1", PORT_BASE)
        second.connect()
        second.select(["t1"])  # new controller cancels the pending timer
        time.sleep(1.4)
        assert runtime.active_ids() == ["t1"]
        second.close()
        time.sleep(1.2)
        assert runtime.active_ids() == []
