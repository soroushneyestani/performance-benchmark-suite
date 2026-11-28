import copy
import json
import tempfile
import unittest
from pathlib import Path

from bench.config import ConfigError, load_config, validate_config, validate_target


PROFILES = Path(__file__).resolve().parents[1] / "profiles"


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(PROFILES / "load.json")

    def assert_invalid_patch(self, message, **updates):
        with self.assertRaisesRegex(ConfigError, message):
            validate_config({**self.config, **updates})

    def test_all_reference_profiles(self):
        observed = {path.stem: load_config(path) for path in PROFILES.glob("*.json")}
        self.assertEqual({"load", "stress", "soak", "controlled-failure", "regression-gate"}, observed.keys())
        for stem, profile in observed.items():
            self.assertEqual(stem, profile["name"])
        self.assertEqual(503, observed["controlled-failure"]["expected_status"])
        self.assertEqual(200, observed["regression-gate"]["expected_status"])
        self.assertGreater(observed["soak"]["duration_seconds"], observed["load"]["duration_seconds"])

    def test_missing_field_and_extra_field(self):
        missing = self.config.copy()
        missing.pop("fixture")
        with self.assertRaisesRegex(ConfigError, "exactly"):
            validate_config(missing)
        self.assert_invalid_patch("exactly", target="https://example.com")

    def test_workload_type_endpoint_and_method(self):
        self.assert_invalid_patch("scenario", scenario="unknown")
        self.assert_invalid_patch("scenario", scenario=[])
        self.assert_invalid_patch("path", path="/work/../failure")
        self.assert_invalid_patch("path", path={})
        self.assert_invalid_patch("requires POST", method="GET")
        self.assert_invalid_patch("200 for /work", expected_status=503)
        self.assert_invalid_patch("200 for /work", expected_status="200")

    def test_vu_and_rate_limits_reject_booleans_and_floats(self):
        for name, values in (("vus", [21, 0, True, 4.0]), ("rate", [101, 0, False, 12.0])):
            for value in values:
                with self.subTest(name=name, value=value):
                    self.assert_invalid_patch(name, **{name: value})
        value = validate_config({**self.config, "vus": 20, "rate": 100})
        self.assertEqual((20, 100), (value["vus"], value["rate"]))

    def test_warmup_grace_and_duration_are_bounded(self):
        self.assert_invalid_patch("duration_seconds", duration_seconds="infinite")
        self.assert_invalid_patch("duration_seconds", duration_seconds=0)
        self.assert_invalid_patch("duration_seconds", duration_seconds=301)
        self.assert_invalid_patch("within 300 seconds", duration_seconds=297)
        self.assert_invalid_patch("warmup_seconds", warmup_seconds=-1)
        self.assert_invalid_patch("within 300 seconds", warmup_seconds=295)
        self.assert_invalid_patch("timeout_ms", timeout_ms=5001)
        self.assert_invalid_patch("timeout_ms", timeout_ms=0)
        self.assertEqual(296, validate_config({**self.config, "duration_seconds": 296})["duration_seconds"])

    def test_thresholds_have_explicit_units_and_strict_numeric_types(self):
        for key, values in (
            ("max_error_rate", [True, -0.01, 1.01, float("nan"), "0"]),
            ("max_p95_ms", [0, -1, 5001, False, float("inf"), "250"]),
        ):
            for value in values:
                with self.subTest(key=key, value=value):
                    thresholds = {**self.config["thresholds"], key: value}
                    self.assert_invalid_patch(key, thresholds=thresholds)
        self.assert_invalid_patch("at least max_p95_ms", thresholds={**self.config["thresholds"], "max_p99_ms": 100})
        self.assert_invalid_patch("exactly", thresholds={"max_p95_ms": 200})

    def test_fixture_seed_and_tags(self):
        self.assert_invalid_patch("fixture", fixture="a b")
        self.assert_invalid_patch("fixture", fixture="x" * 129)
        self.assert_invalid_patch("seed", seed=-1)
        self.assert_invalid_patch("seed", seed=2147483648)
        self.assert_invalid_patch("tag value", tags={"suite": 0})
        self.assert_invalid_patch("tag value", tags={"suite": "white space"})
        self.assert_invalid_patch("tag name", tags={"UPPER": "alpha"})
        self.assert_invalid_patch("at most 8", tags={f"tag_{n}": "alpha" for n in range(9)})

    def test_load_and_soak_are_steady_profiles(self):
        stage = {"rate": 50, "duration_seconds": 1}
        for scenario in ("load", "soak"):
            self.assert_invalid_patch("Only the stress", scenario=scenario, stages=[stage])
        self.assert_invalid_patch("stages must be an array", stages={})

    def test_stress_covers_rise_and_recovery_and_has_exact_duration(self):
        stress = load_config(PROFILES / "stress.json")
        self.assertEqual(stress["duration_seconds"], sum(stage["duration_seconds"] for stage in stress["stages"]))
        self.assertGreater(max(stage["rate"] for stage in stress["stages"]), stress["rate"])
        self.assertEqual(stress["rate"], stress["stages"][-1]["rate"])
        bad = copy.deepcopy(stress)
        bad["stages"][-1]["rate"] = max(stage["rate"] for stage in bad["stages"])
        with self.assertRaisesRegex(ConfigError, "finish below the peak"):
            validate_config(bad)
        with self.assertRaisesRegex(ConfigError, "add up"):
            validate_config({**stress, "duration_seconds": stress["duration_seconds"] + 1})
        with self.assertRaisesRegex(ConfigError, "2 to 12"):
            validate_config({**stress, "stages": stress["stages"][:1]})
        bad = copy.deepcopy(stress)
        bad["stages"][0]["rate"] = 101
        with self.assertRaisesRegex(ConfigError, "stage.rate"):
            validate_config(bad)

    def test_config_file_is_bounded_valid_unique_utf8_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "profile.json"
            with self.assertRaisesRegex(ConfigError, "Unable to read"):
                load_config(file)
            for data, error in (
                (b"{!", "Unable to read"),
                (b"\xff", "Unable to read"),
                (b"[" * 5000 + b"]" * 5000, "Unable to read|profile must contain exactly"),
                (b"0" * (16 * 1024 + 1), "exceeds 16 KiB"),
                (b'{"a":1,"a":2}', "duplicate keys"),
            ):
                with self.subTest(error=error):
                    file.write_bytes(data)
                    with self.assertRaisesRegex(ConfigError, error):
                        load_config(file)
            file.write_text(json.dumps(self.config), encoding="utf-8")
            self.assertEqual(self.config, load_config(file))


class TargetValidationTests(unittest.TestCase):
    def test_canonical_ipv4_loopback_target_is_accepted(self):
        for target in ("http://127.0.0.1:1", "http://127.0.0.1:65535"):
            self.assertEqual(target, validate_target(target))

    def test_noncanonical_and_external_targets_are_rejected(self):
        for target in (
            "http://example.com:80", "https://127.0.0.1:8080", "http://localhost:8080",
            "http://[::1]:8080", "http://127.0.0.2:8080", "http://127.0.0.1:0",
            "http://127.0.0.1:65536", "http://127.0.0.1:080", "http://127.0.0.1:80/",
            "http://127.0.0.1:80?url=external", "http://127.0.0.1:80#frag",
            "http://127.0.0.1:80@192.0.2.1", "http://127.0.0.1:80\n", "file:///tmp/x", None,
        ):
            with self.subTest(target=target), self.assertRaisesRegex(ConfigError, "Target must be"):
                validate_target(target)
