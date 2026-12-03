"""The heartbeat file (#155): its modification time is the last poll, which a
root timer publishes for Prometheus."""

import os

from smith_daemon.heartbeat import Heartbeat


def test_a_beat_creates_the_file(tmp_path):
    path = tmp_path / "heartbeat"
    Heartbeat(path).beat()
    assert path.exists()


def test_a_beat_moves_the_time_of_the_file_forward(tmp_path):
    path = tmp_path / "heartbeat"
    path.touch()
    os.utime(path, (0, 0))
    Heartbeat(path).beat()
    assert path.stat().st_mtime > 0


def test_a_beat_that_cannot_be_written_is_logged_and_never_raises(tmp_path, caplog):
    Heartbeat(tmp_path / "missing" / "heartbeat").beat()
    assert "heartbeat" in caplog.text
