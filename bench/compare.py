"""Compare recorded workloads and describe repeated-run variability."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from bench.report import _number


METRICS = {
    "achieved_rps": ("requests", "achieved_rps", "higher"),
    "error_rate": ("requests", "error_rate", "lower"),
    "p50_ms": ("latency_ms", "p50", "lower"),
    "p95_ms": ("latency_ms", "p95", "lower"),
    "p99_ms": ("latency_ms", "p99", "lower"),
}
WORKLOAD_FIELDS = ("scenario", "rate", "vus", "duration_seconds", "warmup_seconds", "stages", "thresholds")
REQUEST_FIELDS = ("path", "method", "expected_status", "fixture", "seed", "timeout_ms")
VERSION_FIELDS = ("suite_version", "target_version", "k6_version")


def _metrics(report):
    return {key: _number(report[group][field], key) for key, (group, field, _) in METRICS.items()}


def _configuration(report, fields):
    return {field: report["config"][field] for field in fields}


def _provenance(report):
    return {
        **{key: report[key] for key in VERSION_FIELDS},
        "environment": {key: value for key, value in report["environment"].items() if key != "target_image_id"},
        "resource_interval_seconds": report.get("resource_interval_seconds"),
    }


def _revision(report):
    return {
        "source_sha": report["source_sha"],
        "target_binary_sha256": report.get("target_binary_sha256"),
        "target_image_id": report["environment"].get("target_image_id"),
    }


def _source_verified(report):
    sha = report["source_sha"]
    return (
        report.get("source_dirty") is False
        and isinstance(sha, str)
        and len(sha) in (40, 64)
        and all(char in "0123456789abcdef" for char in sha)
    )


def _differences(baseline, candidate):
    candidate_provenance = _provenance(candidate)
    confounders = [key for key, value in _provenance(baseline).items() if value != candidate_provenance[key]]
    request_changes = [key for key in REQUEST_FIELDS if baseline["config"][key] != candidate["config"][key]]
    if confounders or request_changes:
        return "incompatible", confounders + request_changes, None

    workload_changes = [key for key in WORKLOAD_FIELDS if baseline["config"][key] != candidate["config"][key]]
    baseline_metrics, candidate_metrics = _metrics(baseline), _metrics(candidate)
    changes = {}
    for metric, old in baseline_metrics.items():
        new = candidate_metrics[metric]
        delta = new - old
        changes[metric] = {
            "absolute_change": delta,
            "percentage_change": 100 * delta / old if old else None,
            "direction": "higher" if delta > 0 else "lower" if delta < 0 else "unchanged",
            "normally_preferred_direction": METRICS[metric][2],
        }
    if workload_changes:
        return "different_workloads_descriptive_only", workload_changes, changes
    if not _source_verified(baseline) or not _source_verified(candidate):
        return "unverified_source_descriptive_only", ["source_dirty", "source_sha"], changes
    candidate_revision = _revision(candidate)
    revision_changes = [key for key, value in _revision(baseline).items() if value != candidate_revision[key]]
    if revision_changes:
        return "different_source_or_target_same_workload", revision_changes, changes
    return "repeated_workload", [], changes


def compare(reports):
    """Use the first report as baseline and aggregate only matching repeats."""
    if len(reports) < 2:
        raise ValueError("Supply at least two benchmark reports")
    groups = defaultdict(list)
    runs = []
    for report in reports:
        if report.get("schema_version") != 1:
            raise ValueError("Only schema version 1 benchmark reports are supported")
        if report["outcome"] not in {"passed", "threshold_failed"}:
            raise ValueError("Only measured benchmark reports can be compared")
        if _source_verified(report):
            conditions = {
                **_configuration(report, WORKLOAD_FIELDS + REQUEST_FIELDS),
                **_provenance(report),
                **_revision(report),
            }
            group_key = json.dumps(conditions, sort_keys=True)
            groups[group_key].append(report)
        runs.append({
            "run_id": report["run_id"],
            "scenario": report["scenario"],
            "source_sha": report["source_sha"],
            "outcome": report["outcome"],
            "metrics": _metrics(report),
            "measured_requests": report["requests"]["measurement"],
            "measurement_dropped_iterations": report["requests"]["measurement_dropped_iterations"],
            "workload": _configuration(report, WORKLOAD_FIELDS + REQUEST_FIELDS),
        })

    comparisons = []
    for candidate in reports[1:]:
        category, changed_fields, deltas = _differences(reports[0], candidate)
        comparisons.append({
            "candidate_run_id": candidate["run_id"],
            "category": category,
            "changed_fields": changed_fields,
            "deltas": deltas,
        })

    repeats = []
    for group in groups.values():
        if len(group) < 2:
            continue
        per_run = [_metrics(report) for report in group]
        values = {metric: [row[metric] for row in per_run] for metric in METRICS}
        repeats.append({
            "run_ids": [report["run_id"] for report in group],
            "metric_range": {
                metric: {"min": min(observations), "median": median(observations), "max": max(observations)}
                for metric, observations in values.items()
            },
        })
    return {
        "baseline_run_id": reports[0]["run_id"],
        "runs": runs,
        "comparisons": comparisons,
        "repeated_runs": repeats,
        "notes": [
            "These are descriptive comparisons without a significance test.",
            "Latency ranges and medians summarize per-run percentiles. Computing a pooled percentile requires the underlying samples.",
            "Percentage change is null for a zero baseline. Check changes in workload, VU pressure and resource observations before drawing conclusions.",
            "Even with matching recorded conditions, host contention, clock behavior and background activity can affect results.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+", help="paths to report.json, baseline first")
    args = parser.parse_args()
    try:
        result = compare([json.loads(path.read_text(encoding="utf-8")) for path in args.reports])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Comparison failed: {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
