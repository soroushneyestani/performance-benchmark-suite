"""Run a bounded k6 profile against a new owned synthetic target."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import sys
from time import monotonic, sleep
from bench.config import load_config, validate_target
from bench.report import generate
from bench.resources import DOCKER, Sampler


ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
K6_VERSION = "2.4.0"
TOKEN_HEADER = "X-Benchmark-Token"


def clean_environment() -> dict:
    prefixes = ("K6_", "BENCH_", "COMPOSE_")
    ignored = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "GODEBUG",
               "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith(prefixes) and key.upper() not in ignored}


def output(args, *, env=None, timeout=10) -> str:
    return subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                          check=True, timeout=timeout).stdout.strip()


def port_of(url: str) -> int:
    return int(validate_target(url).rsplit(":", 1)[1])


def request(url: str, path: str, token: str) -> dict:
    connection = HTTPConnection("127.0.0.1", port_of(url), timeout=1)
    try:
        connection.request("GET", path, headers={TOKEN_HEADER: token})
        response = connection.getresponse()
        body = response.read(4097)
        if response.status != 200 or len(body) > 4096:
            raise ValueError(f"owned target probe returned HTTP {response.status}")
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("owned target probe did not return a JSON object")
        return data
    finally:
        connection.close()


def require_health(url: str, token: str) -> None:
    if request(url, "/health", token) != {"status": "ok", "version": VERSION}:
        raise ValueError("owned target version or health did not match the suite")


def request_total(url: str, token: str) -> int:
    total = request(url, "/stats", token).get("requests")
    if type(total) is not int or total < 0:
        raise ValueError("owned target did not provide a valid request count")
    return total


def stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


@contextmanager
def native_target(binary: Path, directory: Path, env: dict):
    with (directory / "target.log").open("wb") as log:
        process = subprocess.Popen([str(binary.resolve(strict=True))], cwd=ROOT, env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = monotonic() + 10
            while monotonic() < deadline and process.poll() is None:
                lines = (directory / "target.log").read_text(encoding="utf-8").splitlines()
                if lines and lines[0].startswith("READY "):
                    url = lines[0].removeprefix("READY ")
                    require_health(url, env["BENCH_TOKEN"])
                    yield url, process.pid, None, {"mode": "native", "container_limits": None}
                    return
                sleep(0.05)
            raise ValueError("owned native target failed to start")
        finally:
            stop(process)


@contextmanager
def compose_target(env: dict):
    compose = [*DOCKER, "compose", "-f", str(ROOT / "compose.yaml"),
               "-p", f"benchmark-{secrets.token_hex(6)}"]
    versions = {"docker": output([*DOCKER, "version", "--format", "{{.Server.Version}}"], env=env),
                "compose": output([*DOCKER, "compose", "version", "--short"], env=env)}
    version = re.match(r"(\d+)\.", versions["docker"])
    if version is None or int(version[1]) < 28:
        raise ValueError("Compose benchmarks require Docker Engine 28 or later for loopback port isolation")
    try:
        output([*compose, "up", "--no-build", "-d", "--wait", "--wait-timeout", "25"], env=env, timeout=35)
        port = output([*compose, "port", "target", "8080"], env=env)
        url = f"http://{port}"
        require_health(url, env["BENCH_TOKEN"])
        container = output([*compose, "ps", "-q", "target"], env=env)
        if not re.fullmatch(r"[0-9a-f]{12,64}", container):
            raise ValueError("owned Compose target did not identify one container")
        limits = json.loads(output([*DOCKER, "inspect", "--format", "{{json .HostConfig}}", container], env=env))
        image = output([*DOCKER, "inspect", "--format", "{{.Image}}", container], env=env)
        yield url, None, container, {
            "mode": "compose", "versions": versions,
            "target_image_id": image,
            "container_limits": {"cpu_cores": limits["NanoCpus"] / 1e9,
                                 "memory_bytes": limits["Memory"], "pids": limits["PidsLimit"]},
        }
    finally:
        output([*compose, "down", "--timeout", "3"], env=env, timeout=12)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def git_provenance() -> dict:
    try:
        if Path(output(["git", "rev-parse", "--show-toplevel"])).resolve() == ROOT:
            sha = output(["git", "rev-parse", "--verify", "HEAD"])
            dirty = bool(output(["git", "status", "--porcelain=v1", "--untracked-files=normal"]))
            return {"source_sha": sha, "source_dirty": dirty}
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass
    return {"source_sha": "unavailable (no Git checkout)", "source_dirty": None}


def run(args) -> int:
    config = load_config(args.profile)
    k6 = args.k6.resolve(strict=True)
    env = clean_environment()
    k6_version = output([str(k6), "version"], env=env)
    if not re.match(rf"^k6(?:\.exe)? v{re.escape(K6_VERSION)}(?:\s|$)", k6_version):
        raise ValueError(f"expected k6 v{K6_VERSION}")
    go_version = output(["go", "version"], env=env)
    provenance = git_provenance()
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    empty_config = directory / "k6-options.json"
    empty_config.write_text("{}\n", encoding="utf-8")
    env["BENCH_TOKEN"] = secrets.token_hex(24)
    target = compose_target(env) if args.compose else native_target(args.target_binary, directory, env)
    binary_digest = None if args.compose else hashlib.sha256(args.target_binary.read_bytes()).hexdigest()
    with target as (url, pid, container, target_environment):
        before = request_total(url, env["BENCH_TOKEN"])
        env.update(BENCH_TARGET=url, BENCH_CONFIG=json.dumps(config, separators=(",", ":")))
        args_k6 = [str(k6), "run", "--no-color", "--no-usage-report", "--config", str(empty_config),
                   "--out", "json=points.ndjson", str(ROOT / "scenarios" / "benchmark.js")]
        started = utc_now()
        t0 = monotonic()
        with (directory / "k6.log").open("wb") as log:
            process = subprocess.Popen(args_k6, cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                with Sampler(process.pid, pid, container, clean_environment()) as sampler:
                    code = process.wait(timeout=config["duration_seconds"] + config["warmup_seconds"] + 15)
                    ended = utc_now()
                    wall = monotonic() - t0
            finally:
                stop(process)
        total = request_total(url, env["BENCH_TOKEN"]) - before

    metadata = {
        "run_id": directory.name, "profile": config["name"], "config": config, **provenance,
        "suite_version": VERSION, "k6_version": k6_version, "target_version": VERSION,
        "started_utc": started, "ended_utc": ended, "elapsed_wall_seconds": wall,
        "k6_exit_code": code, "target_requests": total, "environment": {
            "os": platform.system(), "os_release": platform.release(), "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(), "processor": platform.processor() or None,
            "python": platform.python_version(), "go": go_version, **target_environment,
        },
        "resource_interval_seconds": sampler.interval, "target_binary_sha256": binary_digest,
        "warnings": ["CPU percentages use one logical core as 100%.",
                     "Time series and sampling overhead are included in the benchmark environment."],
    }
    write_json(directory / "metadata.json", metadata)
    write_json(directory / "resources.json", sampler.samples)
    if code not in (0, 99):
        raise ValueError(f"k6 failed with exit {code}; see k6.log")
    generate(directory, metadata)
    print(f"{config['name']}: processed {total} owned-target requests (including warm-up), k6 exit {code}")
    print(directory / "REPORT.md")
    return code


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--k6", type=Path, required=True, help="verified pinned k6 executable")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    targets = parser.add_mutually_exclusive_group(required=True)
    targets.add_argument("--target-binary", type=Path, help="built synthetic target executable")
    targets.add_argument("--compose", action="store_true", help="use the prebuilt Compose target")
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, subprocess.SubprocessError, HTTPException) as error:
        print(f"Benchmark failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
