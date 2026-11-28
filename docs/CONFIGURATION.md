# Profile configuration

Pass a UTF-8 JSON profile as the first argument to `python -B -m bench.run`. The checked-in profiles are starting points. Save an adjusted copy with the same fields and give it a distinct `name` and output directory.

```powershell
pwsh ./scripts/verify.ps1
$k6 = python -B scripts/install_k6.py
python -B -m bench.run profiles/load.json --k6 $k6 --target-binary bin/target.exe --output bin/run-load
```

The target binary is `bin/target` on Linux. The output directory must be new. The launcher records the effective configuration in `metadata.json` and `report.json`.

| Field | Accepted values |
| --- | --- |
| `name` | 1–32 lowercase ASCII characters. Start with a letter, then use letters, digits, `_` or `-`. |
| `scenario` | `load`, `stress`, or `soak`. |
| `path`, `method` | `POST /work` or `GET /failure`. The launcher owns the loopback address. |
| `expected_status` | `200` for `/work`. Use `503` for a passing controlled-failure scenario or `200` for an intentional regression-gate failure on `/failure`. |
| `fixture` | 1–128 ASCII letters, digits, `_`, `-` or `.`. `/work` sends this value as JSON. |
| `seed` | Integer from 0 to 2,147,483,647. Identical seeds and fixture strings generate identical response bodies. |
| `vus` | Integer from 1 to 20. Preallocated VUs and maximum VUs use this value. |
| `rate` | Integer from 1 to 100 scheduled iterations per second. This is the steady rate for load, soak and warm-up, and the starting rate for stress. |
| `duration_seconds` | Positive integer number of measurement seconds. |
| `warmup_seconds` | Nonnegative integer. Zero omits the separate warm-up scenario. |
| `timeout_ms` | Integer from 1 to 5,000. Also controls how long in-flight requests may finish at each scenario's end. |
| `thresholds` | `max_error_rate` as a fraction from 0 to 1, and `max_p95_ms` and `max_p99_ms` from 0.001 to 5,000 ms. p99's limit must be at least p95's limit. |
| `tags` | Up to eight labels. Keys use the profile name syntax and values use up to 32 ASCII letters, digits, `_`, `-` or `.`. Metric tags have a `label_` prefix. |
| `stages` | `[]` for load and soak. Stress uses 2–12 objects with `duration_seconds` and `rate`. Durations must sum to the measurement duration and rates must rise above the starting rate before falling below the peak. |

Profiles must be at most 16 KiB and contain each required field exactly once. The complete validated schedule must fit within 300 seconds including warm-up and rounded-up graceful stop windows. Only one workload request is issued per iteration. The maximum configured rate and schedule bound the nominal run to fewer than 30,000 scheduled iterations.

To compare different offered loads, change `rate` while holding `fixture`, `seed`, `vus`, warm-up policy, duration, timeout, thresholds and environment constant. Run both profiles and use the saved configurations to explain the changed workload. Repeat the same profile to assess variation before interpreting small latency differences.

See [Scenarios](SCENARIOS.md), [Thresholds](THRESHOLDS.md) and [Safety boundaries](SECURITY.md).
