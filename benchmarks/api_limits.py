"""
Worst-case uploads for the web API's limits (README: "Web app limits").

Each case is built to be as expensive as the limits allow, from what two
adversarial reviews of the limits found: GST work across many files,
functions that are slow to normalise, thousands of tiny functions, long
file names and long lines that inflate the report. Every case goes through
the real /analyze, child process and timeout included, and the script
prints its status, time and report size.

    python3 benchmarks/api_limits.py
"""

from __future__ import annotations

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

rng = random.Random(7)
OPS = ["+", "-", "*", "//", "%", "|", "&", "^"]


def expr(depth: int) -> str:
    if depth == 0:
        return rng.choice(["a", "b", str(rng.randint(1, 9))])
    return f"({expr(depth - 1)} {rng.choice(OPS)} {expr(depth - 1)})"


def random_function(name: str, statements: int) -> str:
    body = "".join(f"    v{i} = {expr(2)}\n" for i in range(statements))
    return f"def {name}(a, b):\n{body}    return a\n"


def shuffled_function(name: str, pool: list) -> str:
    # every statement writes v, so reordering can't sort them into one canonical order
    lines = pool[:]
    rng.shuffle(lines)
    return f"def {name}(a, b):\n    v = 0\n" + "".join(f"    {s}\n" for s in lines) + "    return v\n"


def tail_use_function(name: str, n: int = 320) -> str:
    # each assignment is used once, at the end: copy propagation re-walks the rest of the body
    body = "".join(f"    a{k} = 0\n" for k in range(n))
    return f"def {name}(a):\n{body}    return ({', '.join(f'a{k}' for k in range(n))},)\n"


POOL = [f"v {rng.choice(['+=', '-=', '*=', '^=', '|='])} {expr(1)}" for _ in range(190)]
CASES = {
    "2 files, 7 random functions each": lambda: [
        "\n".join(random_function(f"f{f}_{k}", 110) for k in range(7)) for f in range(2)],
    "15 files, one shuffled function each": lambda: [shuffled_function("f", POOL) for _ in range(15)],
    "50 files, 20 tiny distinct functions each": lambda: [
        "\n".join(f"def f{f}_{k}(a, b):\n    return {expr(2)}\n" for k in range(20)) for f in range(50)],
    "2 files, 7 slow-to-normalise functions each": lambda: [
        "\n".join(tail_use_function(f"f{k}") for k in range(7)) for _ in range(2)],
    "50 files with 1,000-character names": "names",
    "50 one-line files of quote characters": lambda: [f"x{f} = '" + '"' * 3900 + "'\n" for f in range(50)],
}


def upload(case) -> list:
    if case == "names":
        return [("files", ("'" * 1000 + f"{f}.py", b"x = 1\n")) for f in range(50)]
    return [("files", (f"s{i}.py", src.encode())) for i, src in enumerate(case())]


if __name__ == "__main__":
    client = TestClient(main.app, raise_server_exceptions=False)
    print(f"limits: {main.MAX_FILES} files, {main.MAX_SOURCE_BYTES // 1024} KB, {main.MAX_FUNCTION_NODES} nodes "
          f"per function, {main.MAX_TOTAL_NODES} in all, {main.ANALYSIS_TIMEOUT:g} s\n")
    for name, case in CASES.items():
        files = upload(case)
        start = time.monotonic()
        resp = client.post("/analyze", files=files)
        detail = "" if resp.status_code == 200 else "  " + resp.json()["detail"][:60]
        print(f"{name:45} {resp.status_code}  {time.monotonic() - start:5.1f} s  "
              f"report {len(resp.content) / 1e6:5.1f} MB{detail}", flush=True)
