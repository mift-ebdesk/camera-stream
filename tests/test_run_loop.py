"""Run-loop UX tests: clean end-of-stream and graceful stop are not failures."""

from camstream.cli.run import run_streaming


class FakeHandle:
    """Scriptable handle returning canned statuses, one per poll."""

    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def status(self):
        if len(self.statuses) > 1:
            return self.statuses.pop(0)
        return self.statuses[0]

    def wait(self, timeout=None):
        return 0


def _proc(state, exit_code, tail=()):
    return {
        "name": "rx:t1",
        "state": state,
        "exit_code": exit_code,
        "stats": {"frame": 170, "fps": 30.0},
        "stderr_tail": list(tail),
        "argv": [],
    }


def test_clean_end_of_stream_returns_zero(capsys):
    running = _proc("running", None)
    timed_out = _proc(
        "failed", 1, tail=["udp read: Connection timed out"]
    )
    handle = FakeHandle([{"state": "running", "processes": [running]}, {"state": "failed", "processes": [timed_out]}])
    rc = run_streaming("rx", handle)
    assert rc == 0
    out = capsys.readouterr().out
    assert "stream ended" in out
    assert handle.stopped


def test_real_failure_returns_one(capsys):
    running = _proc("running", None)
    crashed = _proc("failed", 1, tail=["Segmentation fault (core dumped)"])
    handle = FakeHandle([{"state": "running", "processes": [running]}, {"state": "failed", "processes": [crashed]}])
    rc = run_streaming("rx", handle)
    assert rc == 1
    out = capsys.readouterr().out
    assert "exited early" in out


def test_graceful_ctrl_c_returns_zero(capsys):
    running = _proc("running", None)
    handle = FakeHandle([{"state": "running", "processes": [running]}])
    # simulate the loop being interrupted from outside
    import camstream.cli.run as run_mod

    real_sleep = run_mod.time.sleep

    def interrupting_sleep(_seconds):
        handle.statuses.clear()
        handle.statuses.append(
            {
                "state": "running",
                "processes": [_proc("exited", 255)],  # graceful signal exit
            }
        )
        raise KeyboardInterrupt()

    run_mod.time.sleep = interrupting_sleep
    try:
        rc = run_streaming("tx", handle)
    finally:
        run_mod.time.sleep = real_sleep
    assert rc == 0
    assert handle.stopped
    out = capsys.readouterr().out
    assert "frames=170" in out  # summary, not failure
