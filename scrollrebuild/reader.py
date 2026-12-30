"""Streams many byte ranges into shared memory with several processes of many threads each.

Raw frames of Diamond I12 are stored uncompressed, one chunk per frame at a fixed stride, so a band of detector rows of a frame is one
contiguous byte range.  A rebuild reads thousands of such bands per batch of slices; nothing is written to disk."""
from __future__ import annotations

import mmap
import multiprocessing as mp
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple, Sequence

from . import bucket


class Job(NamedTuple):
    key: str
    start: int      # first byte in the object
    size: int       # bytes
    offset: int     # place in the buffer


def _end_with(parent: int) -> None:
    """ends this process when its parent is gone.  If the command is killed from outside, nothing else tells the reading processes, and they would keep
    their share of the memory"""
    while os.getppid() == parent:
        time.sleep(1)
    os._exit(1)


def _serve(buffers, commands, answers, threads: int, parent: int | None = None) -> None:
    if parent:
        threading.Thread(target=_end_with, args=(parent,), daemon=True).start()
    local = threading.local()
    views = [memoryview(b) for b in buffers]

    def fetch(view: memoryview, job: Job) -> None:
        if not hasattr(local, "conn"):
            local.conn = [None]
        bucket.read_range_into(local.conn, job.key, job.start, view[job.offset:job.offset + job.size])

    with ThreadPoolExecutor(threads) as pool:
        while (message := commands.recv()) is not None:
            index, jobs = message
            try:
                list(pool.map(lambda j: fetch(views[index], j), jobs))
                answers.send("ok")
            except Exception as e:      # whatever it was, the main process must hear of it
                answers.send(f"reading failed: {type(e).__name__}: {e}")


class Reader:
    """``start(i, jobs)`` begins to fill buffer ``i``, ``wait()`` returns when it is full.  Create it before CUDA is initialised (it forks).
    Outside Linux the workers are threads of this process: slower on a fast line, but they work everywhere."""

    def __init__(self, buffers: int, size: int, processes: int = 8, threads: int = 16):
        self.size = size
        self.buffers = [mmap.mmap(-1, size) for _ in range(buffers)]
        fork = sys.platform == "linux"
        context = mp.get_context("fork") if fork else mp.get_context()
        self._workers = []
        for _ in range(processes):
            command_in, command_out = context.Pipe(duplex=False)
            answer_in, answer_out = context.Pipe(duplex=False)
            p = (context.Process if fork else threading.Thread)(target=_serve, args=(self.buffers, command_in, answer_out, threads, os.getpid() if fork else None), daemon=True)
            p.start()
            if fork:
                command_in.close()
                answer_out.close()      # now only the process itself holds this end: if it dies, wait() sees the end of the pipe
            self._workers.append((p, command_out, answer_in))

    def start(self, index: int, jobs: Sequence[Job]) -> None:
        n = len(self._workers)
        for k, (_, commands, _) in enumerate(self._workers):
            commands.send((index, list(jobs[k::n])))

    def wait(self) -> None:
        answers = []
        for process, _, pipe in self._workers:
            try:
                answers.append(pipe.recv())
            except EOFError:
                process.join(5)
                raise RuntimeError(f"a reading process ended with exit code {process.exitcode} (-9: the system stopped it, usually for lack of memory; try a smaller --batch or --buffers 1)") from None
        for a in answers:
            if a != "ok":
                raise OSError(a)

    def close(self) -> None:
        for process, commands, _ in self._workers:
            if process.is_alive():
                commands.send(None)
