"""Read and validate the bounded profiles accepted by the benchmark launcher."""

import json
import math
import re
from pathlib import Path


MAX_VUS = 20
MAX_RATE = 100
MAX_DURATION_SECONDS = 300
MAX_TIMEOUT_MS = 5000
MAX_PROFILE_BYTES = 16 * 1024
SCENARIOS = {"load", "stress", "soak"}
ENDPOINT_METHODS = {"/work": "POST", "/failure": "GET"}
PROFILE_FIELDS = {
    "name", "scenario", "path", "method", "expected_status", "fixture", "seed",
    "vus", "rate", "duration_seconds", "warmup_seconds", "timeout_ms", "thresholds",
    "tags", "stages",
}
THRESHOLD_FIELDS = {"max_error_rate", "max_p95_ms", "max_p99_ms"}
STAGE_FIELDS = {"duration_seconds", "rate"}
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")
LABEL = re.compile(r"[A-Za-z0-9_.-]{1,32}")
FIXTURE = re.compile(r"[A-Za-z0-9_.-]{1,128}")
LOOPBACK = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})")


class ConfigError(ValueError):
    """A profile or target is outside the supported benchmark contract."""


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError("Profile objects must not contain duplicate keys")
        result[key] = value
    return result


def _object(value, fields, name):
    if not isinstance(value, dict) or value.keys() != fields:
        expected = ", ".join(sorted(fields))
        raise ConfigError(f"{name} must contain exactly these fields: {expected}")


def _int(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be an integer from {minimum} to {maximum}")


def _match(value, pattern, name):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ConfigError(f"{name} must match {pattern.pattern}")


def _thresholds(thresholds):
    _object(thresholds, THRESHOLD_FIELDS, "thresholds")
    for key, minimum, maximum in (
        ("max_error_rate", 0, 1),
        ("max_p95_ms", 0.001, MAX_TIMEOUT_MS),
        ("max_p99_ms", 0.001, MAX_TIMEOUT_MS),
    ):
        value = thresholds[key]
        if type(value) not in (int, float) or not minimum <= value <= maximum:
            raise ConfigError(f"thresholds.{key} must be a number from {minimum} to {maximum}")
    if thresholds["max_p99_ms"] < thresholds["max_p95_ms"]:
        raise ConfigError("max_p99_ms must be at least max_p95_ms")


def _stages(config):
    stages = config["stages"]
    if not isinstance(stages, list):
        raise ConfigError("stages must be an array")
    if config["scenario"] != "stress":
        if stages:
            raise ConfigError("Only the stress scenario accepts stages")
        return
    if not 2 <= len(stages) <= 12:
        raise ConfigError("Stress requires 2 to 12 stages")
    for stage in stages:
        _object(stage, STAGE_FIELDS, "stage")
        _int(stage["duration_seconds"], 1, MAX_DURATION_SECONDS, "stage.duration_seconds")
        _int(stage["rate"], 1, MAX_RATE, "stage.rate")
    if sum(stage["duration_seconds"] for stage in stages) != config["duration_seconds"]:
        raise ConfigError("Stress stage durations must add up to duration_seconds")
    peak = max(stage["rate"] for stage in stages)
    if peak <= config["rate"] or stages[-1]["rate"] >= peak:
        raise ConfigError("Stress stages must increase the rate and finish below the peak")


def validate_target(target):
    """Accept only a canonical HTTP connection to a single numeric loopback listener."""
    match = LOOPBACK.fullmatch(target) if isinstance(target, str) else None
    if match is None or int(match[1]) > 65535:
        raise ConfigError("Target must be http://127.0.0.1:<port> with a port from 1 to 65535")
    return target


def validate_config(config):
    """Return the profile after validating all fields, types, ranges and schedule bounds."""
    _object(config, PROFILE_FIELDS, "profile")
    _match(config["name"], NAME, "name")
    scenario = config["scenario"]
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        raise ConfigError("scenario must be load, stress, or soak")
    path = config["path"]
    if not isinstance(path, str) or path not in ENDPOINT_METHODS:
        raise ConfigError("path must be /work or /failure")
    if config["method"] != ENDPOINT_METHODS[path]:
        raise ConfigError(f"{path} requires {ENDPOINT_METHODS[path]}")
    status = config["expected_status"]
    if type(status) is not int or status not in (200, 503) or (path == "/work" and status != 200):
        raise ConfigError("expected_status must be 200 for /work or 200 or 503 for /failure")
    _match(config["fixture"], FIXTURE, "fixture")
    _int(config["seed"], 0, 2147483647, "seed")
    _int(config["vus"], 1, MAX_VUS, "vus")
    _int(config["rate"], 1, MAX_RATE, "rate")
    _int(config["duration_seconds"], 1, MAX_DURATION_SECONDS, "duration_seconds")
    _int(config["warmup_seconds"], 0, MAX_DURATION_SECONDS, "warmup_seconds")
    _int(config["timeout_ms"], 1, MAX_TIMEOUT_MS, "timeout_ms")
    grace = math.ceil(config["timeout_ms"] / 1000)
    schedule_seconds = config["duration_seconds"] + grace
    if config["warmup_seconds"]:
        schedule_seconds += config["warmup_seconds"] + grace
    if schedule_seconds > MAX_DURATION_SECONDS:
        raise ConfigError("Schedule including warmup and graceful stops must fit within 300 seconds")
    _thresholds(config["thresholds"])
    tags = config["tags"]
    if not isinstance(tags, dict) or len(tags) > 8:
        raise ConfigError("tags must be an object with at most 8 string labels")
    for key, value in tags.items():
        _match(key, NAME, "tag name")
        _match(value, LABEL, "tag value")
    _stages(config)
    return config


def load_config(path):
    """Read one UTF-8 JSON file with a bounded read and reject duplicate keys."""
    try:
        with Path(path).open("rb") as source:
            raw = source.read(MAX_PROFILE_BYTES + 1)
        if len(raw) > MAX_PROFILE_BYTES:
            raise ConfigError("Profile exceeds 16 KiB")
        config = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except ConfigError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise ConfigError("Unable to read a UTF-8 JSON profile") from exc
    return validate_config(config)
