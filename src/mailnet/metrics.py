"""Timing of operations: a context manager plus a CSV log and summary."""
from __future__ import annotations

import csv
import os
import time
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from typing import Dict, Iterator, List, Optional


class Timer:
    elapsed: float = 0.0


def record(path: str, operation: str, seconds: float) -> None:
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "operation", "time_s"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), operation, f"{seconds:.4f}"])


@contextmanager
def timed(operation: str, path: Optional[str] = None, always: bool = False) -> Iterator[Timer]:
    """Time a block with perf_counter. Logged on success (or always, if always=True)."""
    timer, start, ok = Timer(), time.perf_counter(), False
    try:
        yield timer
        ok = True
    finally:
        timer.elapsed = time.perf_counter() - start
        if path and (ok or always):
            record(path, operation, timer.elapsed)


def summarize(path: str) -> Dict[str, Dict[str, float]]:
    """Per-operation count / mean / min / max from the CSV log."""
    values: Dict[str, List[float]] = defaultdict(list)
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            values[row["operation"]].append(float(row["time_s"]))
    return {
        op: {"n": len(v), "mean": sum(v) / len(v), "min": min(v), "max": max(v)}
        for op, v in values.items()
    }


def format_summary(stats: Dict[str, Dict[str, float]]) -> str:
    if not stats:
        return "No measurements yet."
    lines = [f"{'operation':<20}{'n':>4}{'mean (s)':>11}{'min (s)':>10}{'max (s)':>10}"]
    for op, s in sorted(stats.items()):
        lines.append(f"{op:<20}{int(s['n']):>4}{s['mean']:>11.4f}{s['min']:>10.4f}{s['max']:>10.4f}")
    return "\n".join(lines)
