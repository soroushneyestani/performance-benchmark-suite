"""Exercise every reference profile and verify genuine execution evidence."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bench.resources import DOCKER
from bench.run import clean_environment
from bench.compare import compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k6", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--compose", action="store_true")
    target.add_argument("--target-binary", type=Path)
    args = parser.parse_args()
    target_options = ["--compose"] if args.compose else ["--target-binary", str(args.target_binary.resolve())]
    if args.compose:
        env = {**clean_environment(), "BENCH_TOKEN": secrets.token_hex(24)}
        builder = [*DOCKER, "compose", "-p", "benchmark-build", "-f", "compose.yaml"]
        subprocess.run([*builder, "config", "--quiet"], cwd=ROOT, env=env, check=True, timeout=15)
        subprocess.run([*builder, "build", "target"], cwd=ROOT, env=env, check=True, timeout=180)
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    checks = [("load", "load", 0), ("load-repeat", "load", 0), ("stress", "stress", 0),
              ("soak", "soak", 0), ("controlled-failure", "controlled-failure", 0),
              ("regression-gate", "regression-gate", 99)]
    measured = []
    for name, profile, expected in checks:
        command = [sys.executable, "-X", "utf8", "-B", "-m", "bench.run",
                   f"profiles/{profile}.json", "--k6", str(args.k6.resolve()),
                   "--output", str(directory / name), *target_options]
        completed = subprocess.run(command, cwd=ROOT, timeout=100, check=False)
        if completed.returncode != expected:
            raise ValueError(f"{name} exited {completed.returncode}; expected {expected}")
        data = json.loads((directory / name / "report.json").read_text(encoding="utf-8"))
        correct = data["requests"]["error_rate"] == (1 if expected == 99 else 0)
        counted = data["requests"]["target_received_all_phases"] == (
            data["requests"]["measurement"] + data["requests"]["warmup"]
        )
        if not correct or not counted:
            raise ValueError(f"{name} requests or correctness evidence disagrees with expectation")
        if expected == 0 and profile in {"load", "stress", "soak"}:
            measured.append(data)
        for component in ("generator", "target"):
            if not any(
                row["component"] == component and row["cpu_percent"] and
                (row["rss_bytes"] or row["cgroup_memory_bytes"])
                for row in data["resources"]["aggregates"]
            ):
                raise ValueError(f"{name}: CPU or memory sampling unavailable for {component}")
    (directory / "comparison.json").write_text(
        json.dumps(compare(measured), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"Verified {len(checks)} genuine k6 runs, including expected threshold exit 99")
    print(directory)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Integration failed: {error}") from error
