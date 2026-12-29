"""Measure a complete simulated demonstration in a private database."""

import json
import math
import resource
import statistics
import tempfile
import time
from pathlib import Path

from evalforge.cli import demo
from evalforge.models import Gates
from evalforge.store import Store


def measure():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bench.db"
        db = Store(path)
        db.init()
        start = time.perf_counter()
        keys = demo(db)
        duration = time.perf_counter() - start
        reopened = Store(path)
        runs = [reopened.run(k) for k in keys]
        rows = [x for r in runs for x in r["rows"]]
        times = sorted(r["ms"] for r in rows)
        assert reopened.baseline() == keys[0]
        assert all(reopened.run(k) == db.run(k) for k in keys)
        assert len(rows) == 324 and all(r["status"] == "complete" for r in runs)
        comparisons = [reopened.assessment(keys[0], k, Gates(), False) for k in keys[1:]]
        assert [c["status"] for c in comparisons] == ["PASS", "FAIL"]
        return {
            "provider": "offline (simulated)",
            "cases": len(runs[0]["rows"]),
            "executions": len(rows),
            "seconds": round(duration, 6),
            "cases_per_second": round(len(rows) / duration, 2),
            "median_ms": round(statistics.median(times), 6),
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 6),
            "peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
            "persisted": len(rows),
            "runs": {
                r["config"]["profile"]: {k: r["summary"][k] for k in ["passed", "failed", "error"]}
                for r in runs
            },
            "comparisons": {
                r["config"]["profile"]: {
                    "gate": c["status"],
                    "regressions": list(c["changes"].values()).count("regressed"),
                    "improvements": list(c["changes"].values()).count("improved"),
                }
                for r, c in zip(runs[1:], comparisons, strict=True)
            },
        }


if __name__ == "__main__":
    result = measure()
    Path(__file__).with_name("results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)
