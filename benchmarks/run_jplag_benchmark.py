"""
Benchmark: our Phase 1 (flat GST) and Phase 2 (AST) scores against real
JPlag v5.1.0, run on the same submission set.

This isn't a mocked comparison — it runs the actual JPlag jar (downloaded
from github.com/jplag/JPlag releases; see below) as a subprocess, parses its real
JSON output, and prints it next to our own scores. Re-run this any time
you add new test cases to keep the benchmark honest.

Prerequisites:
    - Java 21+ on PATH (JPlag v5.1.0 needs Java SE 21)
    - jplag-5.1.0-jar-with-dependencies.jar saved as benchmarks/jplag.jar
      (see download command below)

Usage:
    curl -sL -o benchmarks/jplag.jar \\
        https://github.com/jplag/JPlag/releases/download/v5.1.0/jplag-5.1.0-jar-with-dependencies.jar
    python3 benchmarks/run_jplag_benchmark.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "scoring"))

from similarity_score import compare_files  # noqa: E402
from ast_score import compare_asts          # noqa: E402

JPLAG_JAR = ROOT / "benchmarks" / "jplag.jar"

TEST_PAIRS = [
    ("original", "reordered_renamed",
     ROOT / "data/sample_submissions/multi_func_original.py",
     ROOT / "data/sample_submissions/multi_func_reordered_renamed.py"),
    ("original", "with_filler",
     ROOT / "data/sample_submissions/multi_func_original.py",
     ROOT / "data/sample_submissions/multi_func_with_filler.py"),
]


def run_jplag(pairs) -> dict:
    """Run real JPlag on a temp submission directory built from our test
    files, and return {(id1, id2): avg_similarity}."""
    if not JPLAG_JAR.exists():
        print(f"[!] {JPLAG_JAR} not found — skipping real-JPlag comparison.")
        print("    Download it with the curl command in this file's docstring.")
        return {}

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        submissions = tmp / "submissions"
        seen_ids = set()
        for id1, id2, path1, path2 in pairs:
            for sid, path in ((id1, path1), (id2, path2)):
                if sid in seen_ids:
                    continue
                seen_ids.add(sid)
                d = submissions / sid
                d.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, d / "solution.py")

        results_zip = tmp / "results.zip"
        subprocess.run(
            ["java", "-jar", str(JPLAG_JAR), "-l", "python3",
             "-r", str(tmp / "results"), str(submissions), "--mode", "RUN"],
            cwd=tmp, capture_output=True, text=True, timeout=120,
        )

        if not results_zip.exists():
            print("[!] JPlag did not produce results.zip — check its stderr output.")
            return {}

        scores = {}
        with zipfile.ZipFile(results_zip) as zf:
            for name in zf.namelist():
                if name.count("-") == 1 and name.endswith(".json") and "submission" not in name and "overview" not in name and "options" not in name:
                    data = json.loads(zf.read(name))
                    if "similarities" in data:
                        scores[(data["id1"], data["id2"])] = data["similarities"]["AVG"]
        return scores


def main():
    jplag_scores = run_jplag(TEST_PAIRS)

    print(f"{'Pair':<35} {'Ours (GST)':>12} {'Ours (AST)':>12} {'Real JPlag':>12}")
    print("-" * 73)
    for id1, id2, path1, path2 in TEST_PAIRS:
        gst_result = compare_files(str(path1), str(path2))
        ast_result = compare_asts(str(path1), str(path2))
        jplag_score = jplag_scores.get((id1, id2)) or jplag_scores.get((id2, id1))
        jplag_str = f"{jplag_score:.1%}" if jplag_score is not None else "N/A"
        print(f"{id1 + ' vs ' + id2:<35} {gst_result.gst_similarity:>11.1%} "
              f"{ast_result.file_similarity:>12.1%} {jplag_str:>12}")


if __name__ == "__main__":
    main()
