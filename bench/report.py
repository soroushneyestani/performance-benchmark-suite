"""Validate real k6 artifacts and render results for the measured workload."""

from collections import defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import mean


LATENCY_STATS = {
    "p50": "p(50)", "p95": "p(95)", "p99": "p(99)",
    "avg": "avg", "min": "min", "max": "max",
}
WINDOW_SECONDS = 5
THRESHOLD_FAILURE = 99
_POINT_METRICS = {
    "bench_requests", "bench_errors", "bench_latency", "http_reqs", "dropped_iterations",
}


def _mapping(value, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    return value


def _number(value, name):
    if type(value) not in (int, float) or value < 0 or (type(value) is float and not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite nonnegative number")
    return value


def _count(value, name):
    if int(_number(value, name)) != value:
        raise ValueError(f"{name} must be a whole count")
    return int(value)


def _timestamp(value, name):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an ISO 8601 timestamp") from exc
    if parsed.utcoffset() is None:
        raise ValueError(f"{name} must include its UTC offset")
    return parsed


def _values(metrics, name):
    metric = _mapping(metrics.get(name), name)
    return _mapping(metric.get("values"), f"{name}.values")


def _latency(metrics, name, count):
    if not count:
        return None
    values = _values(metrics, name)
    return {
        label: _number(values.get(stat), f"{name}.{stat}")
        for label, stat in LATENCY_STATS.items()
    }


def _thresholds(metrics, exit_code):
    results = []
    for name, metric in metrics.items():
        thresholds = _mapping(metric.get("thresholds", {}), f"{name}.thresholds")
        for expression, result in sorted(thresholds.items()):
            outcome = _mapping(result, expression).get("ok")
            if type(outcome) is not bool:
                raise ValueError(f"Missing threshold outcome for {name} {expression}")
            results.append({"metric": name, "expression": expression, "passed": outcome})
    required = {"bench_requests", "bench_latency", "bench_errors"}
    if not required.issubset(result["metric"] for result in results):
        raise ValueError("Missing request-count, error-rate or latency threshold outcomes")
    passed = all(result["passed"] for result in results)
    if exit_code not in (0, THRESHOLD_FAILURE) or passed != (exit_code == 0):
        raise ValueError(f"k6 exit code {exit_code} disagrees with threshold results")
    return results


def _windows(config):
    duration = config["duration_seconds"]
    start_rate = config["rate"]
    if config["scenario"] == "stress":
        elapsed = 0
        for stage in config["stages"]:
            stop_rate = stage["rate"]
            seconds = stage["duration_seconds"]
            yield elapsed, seconds, start_rate, stop_rate
            start_rate = stop_rate
            elapsed += seconds
    else:
        for elapsed in range(0, duration, WINDOW_SECONDS):
            yield elapsed, min(WINDOW_SECONDS, duration - elapsed), start_rate, start_rate


def _window_report(config, points_path, expected_count):
    windows = list(_windows(config))
    sample_sets = defaultdict(list)
    counts = defaultdict(int)
    http_requests = defaultdict(int)
    without_response = 0
    dropped_by_scenario = defaultdict(int)
    measured_times = []
    with points_path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            item = _mapping(json.loads(line), f"point {line_number}")
            metric = item.get("metric")
            if item.get("type") != "Point" or metric not in _POINT_METRICS:
                continue
            data = _mapping(item.get("data"), f"point {line_number}")
            tags = _mapping(data.get("tags"), f"point {line_number} tags")
            value = data.get("value")
            scenario = tags.get("scenario", tags.get("phase", "unknown"))
            if metric == "http_reqs":
                count = _count(value, metric)
                http_requests[scenario] += count
                if scenario == "measurement" and tags.get("status") == "0":
                    without_response += count
            elif metric == "dropped_iterations":
                dropped_by_scenario[scenario] += _count(value, metric)
            else:
                try:
                    index = int(tags.get("bucket", ""))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Missing measurement bucket at point {line_number}") from exc
                if not 0 <= index < len(windows) or scenario != "measurement":
                    raise ValueError(f"Invalid measurement bucket or scenario at point {line_number}")
                if metric == "bench_requests":
                    counts[index] += _count(value, metric)
                    measured_times.append(_timestamp(data.get("time"), f"point {line_number} time"))
                else:
                    sample_sets[index, metric].append(_number(value, metric))

    if sum(counts.values()) != expected_count or http_requests["measurement"] != expected_count:
        raise ValueError("Measured request counts disagree across k6 summary, custom points and HTTP points")

    timeline = []
    for index, (offset, seconds, start_rate, end_rate) in enumerate(windows):
        errors = sample_sets[index, "bench_errors"]
        latency = sorted(sample_sets[index, "bench_latency"])
        count = counts[index]
        if len(errors) != count or len(latency) != count or set(errors) - {0, 1}:
            raise ValueError(f"Request, latency and error samples disagree in bucket {index}")
        timeline.append({
            "offset_seconds": offset,
            "duration_seconds": seconds,
            "offered_start_rps": start_rate,
            "offered_end_rps": end_rate,
            "nominal_offered_iterations": seconds * (start_rate + end_rate) / 2,
            "requests": count,
            "achieved_rps": count / seconds,
            "errors": int(sum(errors)),
            "error_rate": mean(errors) if errors else None,
            "latency_ms": {
                f"p{percent}": _percentile(latency, percent) for percent in (50, 95, 99)
            } if latency else None,
        })
    span = (max(measured_times) - min(measured_times)).total_seconds() if measured_times else None
    latencies = sorted(value for i in range(len(windows)) for value in sample_sets[i, "bench_latency"])
    return timeline, dict(http_requests), dict(dropped_by_scenario), without_response, span, latencies


def _percentile(sorted_values, percent):
    index = (len(sorted_values) - 1) * percent / 100
    lower = int(index)
    return sorted_values[lower] + (index - lower) * (sorted_values[math.ceil(index)] - sorted_values[lower])


def _verified_latency(metrics, samples):
    reported = _latency(metrics, "bench_latency", len(samples))
    replayed = {
        "p50": _percentile(samples, 50), "p95": _percentile(samples, 95),
        "p99": _percentile(samples, 99), "avg": mean(samples),
        "min": samples[0], "max": samples[-1],
    }
    if any(not math.isclose(reported[key], value, rel_tol=1e-10, abs_tol=1e-12)
           for key, value in replayed.items()):
        raise ValueError("Latency summary disagrees with raw measurement samples in milliseconds")
    return reported


def _resources(path):
    metrics = ("cpu_percent", "rss_bytes", "cgroup_memory_bytes")
    grouped = defaultdict(list)
    samples = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(samples, list):
        raise ValueError("resources.json must contain a sample array")
    for sample in samples:
        sample = _mapping(sample, "resource sample")
        component, source = sample.get("component"), sample.get("source")
        if component not in {"target", "generator"} or not isinstance(source, str) or not source:
            raise ValueError("Resource sample must name its component and source")
        _number(sample.get("elapsed_seconds"), "Resource sample elapsed_seconds")
        for metric in metrics:
            if sample.get(metric) is not None:
                _number(sample[metric], metric)
        grouped[component, source].append(sample)

    aggregates = []
    for (component, source), group in sorted(grouped.items()):
        row = {"component": component, "source": source, "sample_count": len(group)}
        for metric in metrics:
            values = [sample[metric] for sample in group if sample.get(metric) is not None]
            row[metric] = {"sample_mean": mean(values), "sample_max": max(values)} if values else None
        aggregates.append(row)
    return {"aggregates": aggregates, "samples": samples}


def generate(run_dir: Path, metadata: dict) -> dict:
    """Write report.json and REPORT.md after validating the captured evidence."""
    config = _mapping(metadata.get("config"), "config")
    for key in ("source_sha", "suite_version", "k6_version", "target_version"):
        if not isinstance(metadata.get(key), str) or not metadata[key]:
            raise ValueError(f"Missing provenance field {key}")
    _mapping(metadata.get("environment"), "environment")
    start = _timestamp(metadata.get("started_utc"), "started_utc")
    end = _timestamp(metadata.get("ended_utc"), "ended_utc")
    if end <= start:
        raise ValueError("Benchmark end must follow start")
    exit_code = _count(metadata.get("k6_exit_code"), "k6_exit_code")
    if exit_code not in (0, THRESHOLD_FAILURE):
        raise ValueError(f"k6 process failed with exit code {exit_code}; no valid benchmark report")
    target_count = _count(metadata.get("target_requests"), "target_requests")

    summary = _mapping(json.loads((run_dir / "summary.json").read_text(encoding="utf-8")), "summary")
    metrics = _mapping(summary.get("metrics"), "summary.metrics")
    state = _mapping(summary.get("state"), "summary.state")
    duration_ms = _number(state.get("testRunDurationMs"), "testRunDurationMs")
    count = _count(_values(metrics, "bench_requests").get("count"), "bench_requests.count")
    if not count:
        raise ValueError("No measured requests; latency and throughput evidence is unavailable")
    timeline, http_requests, drops, no_response, span, latencies = _window_report(
        config, run_dir / "points.ndjson", count
    )
    latency = _verified_latency(metrics, latencies)
    full_http_count = _count(_values(metrics, "http_reqs").get("count"), "http_reqs.count")
    if sum(http_requests.values()) != full_http_count or set(http_requests) - {"warmup", "measurement"}:
        raise ValueError("HTTP request attribution disagrees with k6 summary")
    dropped_total = _count(_values(metrics, "dropped_iterations").get("count"), "dropped_iterations.count") if "dropped_iterations" in metrics else 0
    if sum(drops.values()) != dropped_total:
        raise ValueError("Dropped iterations disagree across k6 summary and raw points")
    unknown_drops = sum(value for name, value in drops.items() if name not in {"warmup", "measurement"})
    measured_drops = None if unknown_drops else drops.get("measurement", 0)
    failures = sum(window["errors"] for window in timeline)
    rate = _number(_values(metrics, "bench_errors").get("rate"), "bench_errors.rate")
    if not math.isclose(rate, failures / count, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("Error rate disagrees across k6 summary and raw points")

    thresholds = _thresholds(metrics, exit_code)
    resources = _resources(run_dir / "resources.json")
    warnings = list(metadata.get("warnings", []))
    zero_samples = latencies.count(0)
    if zero_samples:
        warnings.append(
            f"k6 recorded zero for {zero_samples}/{count} HTTP durations. "
            "These samples do not establish instantaneous responses."
        )
    if count < 100:
        warnings.append("Fewer than 100 measured requests. The p99 estimate is sensitive to individual samples.")
    if dropped_total:
        warnings.append("Dropped iterations indicate scheduling or available-VU pressure. They do not distinguish target delay from generator limitations.")
    if unknown_drops:
        warnings.append("Some dropped iterations lack a scenario tag. Measurement-only drops and observed scheduled work are unavailable.")
    if target_count != full_http_count:
        warnings.append("Target-received and k6-recorded HTTP request totals differ. Investigate server counters, startup probes or transport failures.")
    for component in ("target", "generator"):
        if not any(row["component"] == component and row["cpu_percent"] for row in resources["aggregates"]):
            warnings.append(f"CPU measurements are unavailable for the {component}.")
        if not any(row["component"] == component and (row["rss_bytes"] or row["cgroup_memory_bytes"]) for row in resources["aggregates"]):
            warnings.append(f"Memory measurements are unavailable for the {component}.")

    duration = config["duration_seconds"]
    report = {
        "schema_version": 1,
        **metadata,
        "run_id": metadata.get("run_id", run_dir.name),
        "scenario": config["scenario"],
        "outcome": "passed" if exit_code == 0 else "threshold_failed",
        "timing": {
            "configured_measurement_seconds": duration,
            "configured_warmup_seconds": config["warmup_seconds"],
            "observed_completion_span_seconds": span,
            "k6_test_seconds": duration_ms / 1000,
            "launcher_elapsed_seconds": (end - start).total_seconds(),
        },
        "requests": {
            "measurement": count,
            "warmup": http_requests.get("warmup", 0),
            "successful": count - failures,
            "failed": failures,
            "with_http_response": count - no_response,
            "without_http_response": no_response,
            "target_received_all_phases": target_count,
            "nominal_offered_iterations": sum(window["nominal_offered_iterations"] for window in timeline),
            "observed_scheduled_iterations": count + measured_drops if measured_drops is not None else None,
            "measurement_dropped_iterations": measured_drops,
            "total_dropped_iterations": dropped_total,
            "dropped_by_scenario": drops,
            "achieved_rps": count / duration,
            "error_rate": rate,
        },
        "latency_ms": latency,
        "zero_duration_samples": zero_samples,
        "successful_latency_ms": _latency(metrics, "bench_success_latency", count - failures),
        "failed_latency_ms": _latency(metrics, "bench_failure_latency", failures),
        "peak_active_vus_all_phases": _count(_values(metrics, "vus").get("max"), "vus.max") if "vus" in metrics else None,
        "thresholds": thresholds,
        "timeline": timeline,
        "resources": resources,
        "warnings": warnings,
    }
    (run_dir / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (run_dir / "REPORT.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def _display(value, suffix="", scale=1):
    return "n/a" if value is None else f"{value / scale:.3f}{suffix}"


def render_markdown(report):
    config, timing, requests = report["config"], report["timing"], report["requests"]
    latency = report["latency_ms"]
    lines = [
        f"# {config['name']} benchmark",
        "",
        f"Run `{report['run_id']}` · {report['scenario']} · **{report['outcome']}**",
        "",
        f"Revision `{report['source_sha']}`, suite {report['suite_version']}, "
        f"target {report['target_version']}, {report['k6_version']}.",
        f"Measured from {report['started_utc']} to {report['ended_utc']} (launcher timestamps).",
        "",
        f"The scheduling window was {timing['configured_measurement_seconds']} s after a "
        f"{timing['configured_warmup_seconds']} s warm-up. The first-to-last measured completion span "
        f"was {_display(timing['observed_completion_span_seconds'], ' s')}. Total k6 execution "
        f"was {_display(timing['k6_test_seconds'], ' s')}.",
        "",
        f"{requests['measurement']} measured HTTP attempts, including {requests['successful']} expected outcomes "
        f"and {requests['failed']} failures. {requests['with_http_response']} returned an HTTP response.",
        f"The target counted {requests['target_received_all_phases']} benchmark requests across all phases. "
        f"Dropped iterations: {requests['measurement_dropped_iterations']} measured, "
        f"{requests['total_dropped_iterations']} across all phases.",
        "",
        f"Throughput: {requests['achieved_rps']:.3f} attempts/s over the configured measurement window "
        f"(nominally {requests['nominal_offered_iterations']:g} offered iterations). Error rate "
        f"{requests['error_rate']:.2%}.",
        "Requests that start in the measurement window can finish during graceful stop. Warm-up attempts are excluded.",
        "",
        f"k6 client HTTP latency: p50 {latency['p50']:.3f} ms, p95 {latency['p95']:.3f} ms, "
        f"p99 {latency['p99']:.3f} ms, average {latency['avg']:.3f} ms.",
        "",
        "## Workload timeline",
        "",
        "| Start (s) | Duration (s) | Offered start → end (/s) | Requests | Achieved (/s) | Errors | p95 (ms) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for window in report["timeline"]:
        p95 = _display(window["latency_ms"]["p95"]) if window["latency_ms"] else "n/a"
        lines.append(
            f"| {window['offset_seconds']} | {window['duration_seconds']} | "
            f"{window['offered_start_rps']} → {window['offered_end_rps']} | {window['requests']} | "
            f"{window['achieved_rps']:.3f} | {window['errors']} | {p95} |"
        )
    lines.extend([
        "",
        "## Resource samples",
        "",
        "| Component | Collector | Samples | Mean CPU (%) | Max sampled CPU (%) | Max sampled RSS (MiB) | Max sampled cgroup memory (MiB) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for row in report["resources"]["aggregates"]:
        cpu, rss, cgroup = row["cpu_percent"], row["rss_bytes"], row["cgroup_memory_bytes"]
        lines.append(
            f"| {row['component']} | {row['source']} | {row['sample_count']} | "
            f"{_display(cpu['sample_mean'] if cpu else None)} | {_display(cpu['sample_max'] if cpu else None)} | "
            f"{_display(rss['sample_max'] if rss else None, scale=2**20)} | "
            f"{_display(cgroup['sample_max'] if cgroup else None, scale=2**20)} |"
        )
    lines.extend(["", "## Thresholds", ""])
    for result in report["thresholds"]:
        verdict = "passed" if result["passed"] else "failed"
        lines.append(f"- `{result['metric']}` `{result['expression']}` {verdict}.")
    if report["warnings"]:
        lines.extend(["", "## Observations and limitations", ""])
        lines.extend(f"- {warning}" for warning in report["warnings"])
    lines.extend(["", "See [report.json](report.json) for run configuration, provenance and resource samples.", ""])
    return "\n".join(lines)
