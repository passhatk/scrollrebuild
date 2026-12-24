"""Whatever goes wrong in a reading process must end the run with a message, never let it wait for ever."""
import http.client
import os

import pytest

from scrollrebuild import bucket
from scrollrebuild.reader import Job, Reader


def test_failure_of_a_reading_process_is_reported(monkeypatch):
    monkeypatch.setattr(bucket, "read_range_into", lambda *a, **k: os._exit(7))
    reader = Reader(1, 4096, processes=2, threads=1)
    reader.start(0, [Job("x", 0, 16, 0), Job("x", 0, 16, 16)])
    with pytest.raises(RuntimeError, match="exit code 7"):
        reader.wait()


def test_errors_while_reading_are_reported(monkeypatch):
    def broken(*a, **k):
        raise ValueError("not an operating system error")

    monkeypatch.setattr(bucket, "read_range_into", broken)
    reader = Reader(1, 4096, processes=1, threads=1)
    reader.start(0, [Job("x", 0, 16, 0)])
    with pytest.raises(OSError, match="not an operating system error"):
        reader.wait()
    reader.close()


def test_bytes_arrive_where_they_belong(monkeypatch):
    monkeypatch.setattr(bucket, "read_range_into", lambda conn, key, start, view: view.__setitem__(slice(None), bytes([start % 251]) * len(view)))
    reader = Reader(2, 1 << 16, processes=3, threads=2)
    jobs = [Job("x", k, 16, 16 * k) for k in range(500)]
    reader.start(1, jobs)
    reader.wait()
    assert all(reader.buffers[1][16 * k: 16 * k + 16] == bytes([k % 251]) * 16 for k in range(500))
    assert not any(reader.buffers[0][:8000])
    reader.close()


@pytest.mark.parametrize("failures", [2, 99])
def test_a_connection_that_breaks_off_is_tried_again(monkeypatch, failures):
    asked = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            asked.append(1)
            if len(asked) <= failures:
                raise http.client.IncompleteRead(b"half", 4)
            return b"whole"

    monkeypatch.setattr(bucket.urllib.request, "urlopen", lambda *a, **k: Answer())
    monkeypatch.setattr(bucket.time, "sleep", lambda seconds: None)
    if failures == 2:
        assert bucket.read("x") == b"whole"
        assert len(asked) == 3
    else:
        with pytest.raises(OSError, match="connection broke off"):
            bucket.read("x")
