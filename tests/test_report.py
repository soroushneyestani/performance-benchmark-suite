"""Contract checks for benchmark evidence, including inconsistent inputs."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bench.compare import compare
from bench.report import generate


STATS = {"p(50)": 2, "p(95)": 2.9, "p(99)": 2.98, "avg": 2, "min": 1, "max": 3}


def _metric(values, expression=None, passed=True):
    result = {"values": values}
    if expression:
        result["thresholds"] = {expression: {"ok": passed}}
    return result


def _point(metric, value, scenario="measurement", bucket="0", time="2026-11-28T08:00:00Z", **tags):
    return {
        "metric": metric,
        "type": "Point",
        "data": {"value": value, "time": time, "tags": {"scenario": scenario, "bucket": bucket, **tags}},
    }


class BenchmarkReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.config = {
            "name": "synthetic-parser-test", "scenario": "load", "vus": 2,
            "duration_seconds": 8, "warmup_seconds": 1, "rate": 2,
            "stages": [], "path": "/work", "method": "POST", "expected_status": 200,
            "fixture": "parser-fixture", "seed": 18, "timeout_ms": 500,
            "thresholds": {"max_error_rate": 0, "max_p95_ms": 10, "max_p99_ms": 10},
            "tags": {},
        }
        self.metadata = {
            "run_id": "example-run", "config": self.config, "source_sha": "e" * 40, "source_dirty": False,
            "suite_version": "0.1.0", "target_version": "0.1.0", "k6_version": "k6 v2.4.0",
            "environment": {"os": "synthetic", "architecture": "test"},
            "started_utc": "2026-11-28T08:00:00Z", "ended_utc": "2026-11-28T08:00:10Z",
            "k6_exit_code": 0, "target_requests": 4,
        }
        self.summary = {
            "state": {"testRunDurationMs": 9500},
            "metrics": {
                "bench_requests": _metric({"count": 3}, "count>0"),
                "bench_latency": _metric(deepcopy(STATS), "p(95)<=10"),
                "bench_errors": _metric({"rate": 0}, "rate<=0"),
                "bench_success_latency": _metric(deepcopy(STATS)),
                "http_reqs": _metric({"count": 4}),
                "vus": _metric({"max": 2}),
            },
        }
        self.points = [_point("http_reqs", 1, scenario="warmup")]
        for index, latency in enumerate((1, 2, 3)):
            bucket = "0" if index < 2 else "1"
            self.points.extend((
                _point("bench_requests", 1, bucket=bucket, time=f"2026-11-28T08:00:0{index + 2}Z"),
                _point("bench_latency", latency, bucket=bucket),
                _point("bench_errors", 0, bucket=bucket),
                _point("http_reqs", 1),
            ))
        self.resources = [
            {"elapsed_seconds": 0, "component": "target", "source": "sample-source",
             "cpu_percent": None, "rss_bytes": 1048576},
            {"elapsed_seconds": 1, "component": "target", "source": "sample-source",
             "cpu_percent": 2, "rss_bytes": 2097152},
            {"elapsed_seconds": 2, "component": "target", "source": "sample-source",
             "cpu_percent": 6, "rss_bytes": 1048576},
        ]

    def _generate(self):
        (self.directory / "summary.json").write_text(json.dumps(self.summary), encoding="utf-8")
        (self.directory / "resources.json").write_text(json.dumps(self.resources), encoding="utf-8")
        (self.directory / "points.ndjson").write_text(
            "\n".join(json.dumps(point) for point in self.points), encoding="utf-8",
        )
        return generate(self.directory, self.metadata)

    def test_combines_provenance_k6_and_resource_results(self):
        report = self._generate()
        self.assertEqual(report["source_sha"], self.metadata["source_sha"])
        self.assertEqual(report["environment"], self.metadata["environment"])
        self.assertEqual(report["config"]["seed"], self.config["seed"])
        self.assertEqual(report["requests"]["measurement"], 3)
        self.assertEqual(report["requests"]["warmup"], 1)
        self.assertEqual(report["requests"]["achieved_rps"], 3 / 8)
        self.assertEqual(report["requests"]["nominal_offered_iterations"], 16)
        self.assertEqual(report["timing"]["observed_completion_span_seconds"], 2)
        self.assertEqual(report["timing"]["k6_test_seconds"], 9.5)
        self.assertEqual(report["latency_ms"]["p99"], 2.98)
        self.assertEqual(report["peak_active_vus_all_phases"], 2)
        self.assertEqual(report["resources"]["aggregates"][0]["cpu_percent"]["sample_mean"], 4)
        self.assertEqual(report["resources"]["aggregates"][0]["rss_bytes"]["sample_max"], 2097152)
        self.assertIsNone(report["resources"]["aggregates"][0]["cgroup_memory_bytes"])
        self.assertEqual(json.loads((self.directory / "report.json").read_text(encoding="utf-8")), report)
        markdown = (self.directory / "REPORT.md").read_text(encoding="utf-8")
        self.assertIn("0.375 attempts/s", markdown)
        self.assertIn("p99 2.980 ms", markdown)
        self.assertIn("| 5 | 3 | 2 → 2 | 1 | 0.333 | 0 | 3.000 |", markdown)
        self.assertIn("Memory measurements are unavailable for the generator", markdown)

    def test_stress_uses_stage_durations_and_integrates_ramping_offer(self):
        self.config.update(scenario="stress", stages=[
            {"duration_seconds": 3, "rate": 10}, {"duration_seconds": 5, "rate": 4},
        ])
        report = self._generate()
        windows = report["timeline"]
        self.assertEqual([window["offset_seconds"] for window in windows], [0, 3])
        self.assertEqual([window["nominal_offered_iterations"] for window in windows], [18, 35])
        self.assertEqual(report["requests"]["nominal_offered_iterations"], 53)

    def test_negative_threshold_is_recorded_as_failure(self):
        self.metadata.update(k6_exit_code=99, target_requests=3)
        self.summary["metrics"]["bench_errors"] = _metric({"rate": 1 / 3}, "rate<=0", passed=False)
        self.summary["metrics"]["bench_failure_latency"] = _metric(deepcopy(STATS))
        next(point for point in self.points if point["metric"] == "bench_errors")["data"]["value"] = 1
        next(point for point in self.points if point["metric"] == "http_reqs" and point["data"]["tags"]["scenario"] == "measurement")["data"]["tags"]["status"] = "0"
        report = self._generate()
        self.assertEqual(report["outcome"], "threshold_failed")
        self.assertEqual(report["requests"]["successful"], 2)
        self.assertEqual(report["requests"]["failed"], 1)
        self.assertEqual(report["requests"]["without_http_response"], 1)
        self.assertAlmostEqual(report["requests"]["error_rate"], 1 / 3)
        self.assertTrue(any("totals differ" in warning for warning in report["warnings"]))

    def test_reports_drops_by_phase(self):
        self.points.extend((_point("dropped_iterations", 1, scenario="warmup"), _point("dropped_iterations", 2)))
        self.summary["metrics"]["dropped_iterations"] = _metric({"count": 3})
        requests = self._generate()["requests"]
        self.assertEqual(requests["measurement_dropped_iterations"], 2)
        self.assertEqual(requests["total_dropped_iterations"], 3)
        self.assertEqual(requests["observed_scheduled_iterations"], 5)

    def test_missing_drop_attribution_is_not_reported_as_zero(self):
        self.points.append(_point("dropped_iterations", 1, scenario="unknown"))
        self.summary["metrics"]["dropped_iterations"] = _metric({"count": 1})
        requests = self._generate()["requests"]
        self.assertIsNone(requests["measurement_dropped_iterations"])
        self.assertIsNone(requests["observed_scheduled_iterations"])
        self.assertEqual(requests["total_dropped_iterations"], 1)

    def test_missing_percentile_is_rejected(self):
        del self.summary["metrics"]["bench_latency"]["values"]["p(99)"]
        with self.assertRaisesRegex(ValueError, r"bench_latency\.p\(99\)"):
            self._generate()

    def test_zero_duration_qualification_and_summary_replay(self):
        for point in self.points:
            if point["metric"] == "bench_latency" and point["data"]["value"] <= 2:
                point["data"]["value"] = 0
        self.summary["metrics"]["bench_latency"]["values"] = {
            "p(50)": 0, "p(95)": 2.7, "p(99)": 2.94, "avg": 1, "min": 0, "max": 3,
        }
        report = self._generate()
        self.assertEqual(report["latency_ms"]["p50"], 0)
        self.assertEqual(report["zero_duration_samples"], 2)
        self.assertIn("k6 recorded zero for 2/3 HTTP durations",
                      (self.directory / "REPORT.md").read_text(encoding="utf-8"))
        self.summary["metrics"]["bench_latency"]["values"]["p(99)"] = 2940
        with self.assertRaisesRegex(ValueError, "Latency summary disagrees"):
            self._generate()

    def test_missing_raw_request_samples_are_rejected(self):
        self.points.pop()
        with self.assertRaisesRegex(ValueError, "request counts disagree"):
            self._generate()

    def test_missing_resource_attribution_is_rejected(self):
        self.resources[0].pop("source")
        with self.assertRaisesRegex(ValueError, "must name its component and source"):
            self._generate()

    def test_process_failure_cannot_become_valid_report(self):
        self.metadata["k6_exit_code"] = 106
        with self.assertRaisesRegex(ValueError, "process failed with exit code 106"):
            self._generate()
        self.assertFalse((self.directory / "report.json").exists())

    def test_missing_environment_provenance_is_rejected(self):
        self.metadata.pop("environment")
        with self.assertRaisesRegex(ValueError, "environment must be an object"):
            self._generate()

    def test_comparison_identifies_repeats_workload_changes_and_incompatibility(self):
        baseline = self._generate()
        repeat = deepcopy(baseline)
        repeat["run_id"] = "repeat"
        repeat["latency_ms"]["p99"] = 5
        repeat["requests"]["error_rate"] = 0.1
        stress = deepcopy(baseline)
        stress.update(run_id="stress", scenario="stress")
        stress["config"].update(scenario="stress", stages=[{"duration_seconds": 8, "rate": 16}])
        unavailable = deepcopy(baseline)
        unavailable["run_id"] = "other-environment"
        unavailable["environment"]["os"] = "different"
        result = compare([baseline, repeat, stress, unavailable])
        self.assertEqual(result["baseline_run_id"], "example-run")
        observations = result["comparisons"]
        self.assertEqual(observations[0]["category"], "repeated_workload")
        self.assertAlmostEqual(observations[0]["deltas"]["p99_ms"]["absolute_change"], 2.02)
        self.assertIsNone(observations[0]["deltas"]["error_rate"]["percentage_change"])
        self.assertEqual(observations[1]["category"], "different_workloads_descriptive_only")
        self.assertEqual(observations[2]["changed_fields"], ["environment"])
        self.assertIsNone(observations[2]["deltas"])
        self.assertEqual(result["repeated_runs"][0]["metric_range"]["p99_ms"], {"min": 2.98, "median": 3.99, "max": 5})

    def test_comparison_keeps_dirty_source_out_of_repeat_aggregates(self):
        baseline = self._generate()
        candidate = {**baseline, "source_dirty": True, "run_id": "dirty"}
        result = compare([baseline, candidate])
        self.assertEqual(result["comparisons"][0]["category"], "unverified_source_descriptive_only")
        self.assertEqual(result["repeated_runs"], [])

    def test_comparison_distinguishes_target_image_revisions_from_environment_changes(self):
        baseline = self._generate()
        baseline["environment"].update(mode="compose", target_image_id="sha256:example-a")
        candidate = deepcopy(baseline)
        candidate.update(source_sha="f" * 40, run_id="candidate")
        candidate["environment"]["target_image_id"] = "sha256:example-b"
        comparison = compare([baseline, candidate])["comparisons"][0]
        self.assertEqual(comparison["category"], "different_source_or_target_same_workload")
        self.assertEqual(comparison["changed_fields"], ["source_sha", "target_image_id"])


if __name__ == "__main__":
    unittest.main()
