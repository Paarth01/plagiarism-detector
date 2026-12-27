"""
Run a function in a child process with a time limit; api/main.py uses this
for /analyze, whose cost no input limit can fully bound.

The child is a fresh interpreter (spawn: forking a threaded server is
unsafe). The parent waits for the child's answer or its exit, whichever
comes first, so a crash is reported at once rather than at the time limit;
the child exits if the parent dies, so it never outlives the server that
would have stopped it. Only the standard library is imported here, because
the child imports this module too.
"""

from __future__ import annotations

import multiprocessing
import multiprocessing.connection
import os
import threading

_spawn = multiprocessing.get_context("spawn")


def run_isolated(timeout: float, fn, *args):
    """fn(*args) in a child process. Raises multiprocessing.TimeoutError after
    timeout seconds, ChildProcessError if the child dies without answering,
    or whatever fn raised. fn must be importable by name in the child."""
    reader, writer = _spawn.Pipe(duplex=False)
    child = _spawn.Process(target=_child, args=(writer, fn, args), daemon=True)
    child.start()
    writer.close()
    try:
        if not multiprocessing.connection.wait([reader, child.sentinel], timeout):
            raise multiprocessing.TimeoutError
        try:
            ok, value = reader.recv()
        except EOFError:
            raise ChildProcessError(f"the child process exited with code {child.exitcode} without answering") from None
    finally:
        if child.is_alive():
            child.kill()
        child.join()
        reader.close()
    if not ok:
        raise value
    return value


def _child(conn, fn, args) -> None:
    parent = multiprocessing.parent_process()
    threading.Thread(target=lambda: (parent.join(), os._exit(1)), daemon=True).start()
    try:
        result = (True, fn(*args))
    except Exception as e:  # sent back and re-raised in the parent
        result = (False, e)
    conn.send(result)
