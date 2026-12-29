import math
import statistics

from .models import Gates


def summarize(rows, config):
    total = len(rows)

    def rate(items):
        return sum(r["status"] == "passed" for r in items) / len(items) if items else None

    times = sorted(r["ms"] for r in rows if "ms" in r)
    structured = [r for r in rows if r["method"] == "json"]
    valid = sum(r["checks"].get("Schema", {}).get("passed", False) for r in structured)
    usage = [r.get("usage") for r in rows]
    if config.get("judge"):
        usage.extend(r.get("judge_usage") for r in rows)
    tokens = cost = None
    if usage and all(usage):
        tokens = sum(u["total"] for u in usage)
        if None not in (config.get("input_price"), config.get("output_price")) and all(
            u["input"] is not None
            and u["output"] is not None
            and u["input"] + u["output"] + (u["thinking"] or 0) == u["total"]
            for u in usage
        ):
            cost = (
                sum(
                    u["input"] * config["input_price"]
                    + (u["total"] - u["input"]) * config["output_price"]
                    for u in usage
                )
                / 1e6
            )
    return dict(
        total=total,
        **{
            s: sum(r["status"] == s for r in rows)
            for s in ("passed", "failed", "error", "not_evaluated")
        },
        rate=rate(rows),
        categories={
            c: rate([r for r in rows if r["category"] == c])
            for c in sorted({r["category"] for r in rows})
        },
        compliance=valid / len(structured) if structured else None,
        mean_ms=statistics.mean(times) if times else None,
        median_ms=statistics.median(times) if times else None,
        p95_ms=times[math.ceil(0.95 * len(times)) - 1] if times else None,
        tokens=tokens,
        cost_usd=cost,
    )


def compare(base, candidate, gates: Gates):
    a, b = base["summary"], candidate["summary"]
    same = base["dataset"] == candidate["dataset"]

    def outcomes(run):
        return {r["id"]: r["status"] for r in run["rows"] if r["status"] != "not_evaluated"}

    left, right = map(outcomes, (base, candidate))
    changes = {}
    if same:
        for key in sorted(left.keys() | right.keys()):
            x, y = left.get(key), right.get(key)
            changes[key] = (
                "missing baseline"
                if not x
                else "missing candidate"
                if not y
                else "unchanged"
                if x == y
                else "improved"
                if y == "passed"
                else "regressed"
                if x == "passed"
                else "changed failure"
            )
    decisions = []

    def rule(name, value, bound, minimum=True):
        status = (
            "INSUFFICIENT EVIDENCE"
            if value is None
            else "PASS"
            if (value >= bound if minimum else value <= bound)
            else "FAIL"
        )
        decisions.append(
            {
                "rule": name,
                "value": value,
                "threshold": bound,
                "status": status,
                "reason": f"{name} requires {'≥' if minimum else '≤'} {bound:g}, observed {round(value, 6) if value is not None else 'unavailable'}",
            }
        )

    complete = (
        same
        and left.keys() == right.keys()
        and all(
            r["status"] == "complete" and not r["summary"]["not_evaluated"]
            for r in (base, candidate)
        )
        and base["config"]["judge"] == candidate["config"]["judge"]
    )
    rule("Comparable complete runs", 1 if complete else None, 1)
    rule("Pass rate", b["rate"], gates.minimum)
    rule("Decline", round(a["rate"] - b["rate"], 10) if complete else None, gates.decline, False)
    if gates.compliance:
        rule("Schema compliance", b["compliance"], gates.compliance)
    rule("Error rate", b["error"] / b["total"], gates.errors, False)
    for cat, val in gates.critical.items():
        rule(cat, b["categories"].get(cat), val)
    if gates.latency_ms:
        rule("P95 ms", b["p95_ms"], gates.latency_ms, False)
    status = next(
        (s for s in ("INSUFFICIENT EVIDENCE", "FAIL") if any(d["status"] == s for d in decisions)),
        "PASS",
    )
    return {
        "baseline": base["id"],
        "candidate": candidate["id"],
        "before": a,
        "after": b,
        "changes": changes,
        "decisions": decisions,
        "status": status,
        "gates": gates.model_dump(),
        "limitation": ""
        if complete
        else "Different dataset fingerprints"
        if not same
        else "Check case coverage, run completion and judge settings",
    }
