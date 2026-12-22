#!/usr/bin/env python3
"""Run a part's Criterion benchmarks pinned to one core and record them.

Writes bench/results.csv in the given worktree of ~/code/prop: one row per
benchmark and run, with Criterion's median and its confidence interval, and
what the blog needs to say how they were taken.  The blog's #+BENCH:
directive reads that file from the part's branch.

    bench_record.py WORKTREE [--runs 3] [--cpu 2] [-- CRITERION FILTER...]

The benchmarks are compiled on every core first, then each run is pinned
with `taskset -c CPU`.  A run waits while the load average is above
--max-load.  The tree of the code measured is recorded, so the blog can
check that the branch still holds that code.
"""

import argparse
import csv
import datetime
import glob
import json
import os
import subprocess
import sys
import time

FIELDS = [
    "family", "prover", "n", "run", "median_ns", "lower_ns", "upper_ns",
    "tree", "date", "cpu", "pinned", "load_start", "load_end",
]


def sh(args, cwd, capture=False):
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=capture)
    if result.returncode != 0:
        sys.exit(f"bench-record: `{' '.join(args)}` failed"
                 + (f":\n{result.stderr}" if capture else ""))
    return (result.stdout or "").strip()


def load():
    return os.getloadavg()[0]


def cpu_name(cpu):
    with open("/proc/cpuinfo") as handle:
        for line in handle:
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return f"cpu {cpu}"


def results_since(target, start):
    """Criterion's medians for the benchmarks measured after START."""
    rows = []
    for path in glob.glob(os.path.join(target, "**", "new", "estimates.json"),
                          recursive=True):
        if os.path.getmtime(path) < start:
            continue
        with open(os.path.join(os.path.dirname(path), "benchmark.json")) as h:
            meta = json.load(h)
        with open(path) as h:
            median = json.load(h)["median"]
        rows.append({
            "family": meta["group_id"],
            "prover": meta["function_id"],
            "n": meta["value_str"],
            "median_ns": f"{median['point_estimate']:.1f}",
            "lower_ns": f"{median['confidence_interval']['lower_bound']:.1f}",
            "upper_ns": f"{median['confidence_interval']['upper_bound']:.1f}",
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("worktree")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cpu", type=int, default=2)
    parser.add_argument("--max-load", type=float, default=1.5)
    parser.add_argument("--bench", default="provers")
    parser.add_argument("filters", nargs="*")
    options = parser.parse_args()
    tree_dir = os.path.abspath(os.path.expanduser(options.worktree))

    if sh(["git", "status", "--porcelain", "--", ".", ":!bench"], tree_dir,
          capture=True):
        sys.exit("bench-record: the worktree has uncommitted code changes")
    tree = sh(["git", "rev-parse", "HEAD^{tree}"], tree_dir, capture=True)
    target = os.path.join(tree_dir, "target", "criterion")
    cargo = ["nix", "develop", "-c", "cargo", "bench", "--bench", options.bench]

    sh(cargo + ["--no-run"], tree_dir)
    rows = []
    for run in range(1, options.runs + 1):
        while load() > options.max_load:
            print(f"bench-record: load {load():.2f}, waiting", flush=True)
            time.sleep(60)
        start, load_start = time.time(), load()
        sh(["nix", "develop", "-c", "taskset", "-c", str(options.cpu)]
           + cargo[3:] + ["--", "--noplot"] + options.filters, tree_dir)
        load_end = load()
        found = results_since(target, start)
        if not found:
            sys.exit("bench-record: Criterion wrote no results")
        for row in found:
            row.update(run=run, load_start=f"{load_start:.2f}",
                       load_end=f"{load_end:.2f}")
        rows += found
        print(f"bench-record: run {run}: {len(found)} benchmarks, "
              f"load {load_start:.2f} to {load_end:.2f}", flush=True)

    date = datetime.date.today().isoformat()
    for row in rows:
        row.update(tree=tree, date=date, cpu=cpu_name(options.cpu),
                   pinned=f"taskset -c {options.cpu}")
    rows.sort(key=lambda r: (r["family"], r["prover"], int(r["n"]), r["run"]))
    os.makedirs(os.path.join(tree_dir, "bench"), exist_ok=True)
    out = os.path.join(tree_dir, "bench", "results.csv")
    with open(out, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"bench-record: {len(rows)} rows in {out}; commit it on the branch")


if __name__ == "__main__":
    main()
