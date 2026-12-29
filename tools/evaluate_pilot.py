"""Summarize anonymized, independently labelled pilot observations for a single AAR."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

FIELDS = ["aar_sha256", "control", "expected", "result", "latency_ms"]
CONTROLS = ("app_identity", "device_integrity", "app_access", "root", "hook", "runtime")
RESULTS = {"ALLOW", "DENY", "STEP_UP", "UNAVAILABLE"}


def evaluate(stream, digest):
    reader = csv.DictReader(stream)
    if reader.fieldnames != FIELDS:
        raise ValueError("Unexpected columns. Use exactly " + ",".join(FIELDS))
    totals = {}
    times = {}
    for number, row in enumerate(reader, start=2):
        control, expected, result = row["control"], row["expected"], row["result"]
        elapsed = row["latency_ms"] or ""
        if (None in row or row["aar_sha256"] != digest or control not in CONTROLS
                or expected not in {"ALLOW", "HOLD"} or result not in RESULTS
                or not elapsed.isascii() or not elapsed.isdigit() or len(elapsed) > 9):
            raise ValueError(f"Invalid or mismatched observation on row {number}")
        record = totals.setdefault(control, {
            "samples": 0, "expected_allow": 0, "expected_hold": 0, "false_blocks": 0,
            "missed_holds": 0, "correct_holds": 0, "unavailable": 0,
        })
        record["samples"] += 1
        record["expected_allow" if expected == "ALLOW" else "expected_hold"] += 1
        if result == "UNAVAILABLE":
            record["unavailable"] += 1
        elif expected == "ALLOW" and result != "ALLOW":
            record["false_blocks"] += 1
        elif expected == "HOLD":
            record["missed_holds" if result == "ALLOW" else "correct_holds"] += 1
        times.setdefault(control, []).append(int(elapsed))
    if not totals:
        raise ValueError("No observations supplied")
    for control, samples in times.items():
        totals[control]["p95_ms"] = sorted(samples)[(95 * len(samples) - 1) // 100]
    return {"aar_sha256": digest, "observed": totals,
            "unmeasured": sorted(set(CONTROLS) - totals.keys())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--aar", type=Path,
                        default=Path(__file__).resolve().parents[1] / "dist/LibrarySecurity.aar")
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8", newline="") as data:
            print(json.dumps(evaluate(data, hashlib.sha256(args.aar.read_bytes()).hexdigest()), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
