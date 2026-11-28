# Testing and troubleshooting

Run these commands from the repository root with Go 1.27.4, Python 3.13 and PowerShell 7. The portable k6 installer supports Windows and Linux on x86-64. Compose verification uses Docker with the Compose v2 plugin and an owned local engine.

```powershell
pwsh ./scripts/verify.ps1
pwsh ./scripts/verify.ps1 -Integration
pwsh ./scripts/verify.ps1 -Integration -Compose
```

The first command verifies module dependencies, formatting, `go vet`, Go tests, Python tests, and the native build. The second adds a real k6 integration suite using native target processes. The third validates the Compose configuration, builds the container image and runs the same integration suite with isolated services. Each integration invocation writes a fresh directory under `bin/integration/`.

Run only the independent tests with `go test -count=1 ./...` and `python -B -m unittest discover -s tests -v`. Read [Scenarios](SCENARIOS.md) for commands to run one profile at a time.

## Integration acceptance

The integration suite runs load twice, stress once, soak once, and both controlled error profiles. It checks process exits, successful report generation, expected error rates, measured CPU and memory for the generator and target, and agreement between k6 requests and the target's authenticated request counter. `regression-gate` must fail k6's error-rate threshold and exit 99. `controlled-failure` must pass with HTTP 503 classified as expected. [Gate definitions](THRESHOLDS.md)

The hosted workflow also checks licensing, scans Git history for credentials and builds and verifies the source archive for the workflow SHA. Review the workflow result and its artifact before treating a hosted run as release evidence. [CI workflow](../.github/workflows/ci.yml)

## Troubleshooting

| Symptom | Inspect and act |
| --- | --- |
| Profile rejected | Check the field names, integer limits, required threshold values, supported route and method, and schedule including graceful stop. [Configuration](CONFIGURATION.md) |
| Target startup or health fails | Rebuild the target using the verifier. Inspect `target.log` for native mode. For Compose, verify the local engine, image build and service health. A destination or token mismatch should stop the run before k6 begins. |
| k6 missing, version mismatch or archive checksum error | Run `python -B scripts/install_k6.py` and pass the printed executable path. A mismatched cached archive must be replaced with the matching official release asset before use. |
| `k6.log` reports threshold failure and exit 99 | Check whether you ran `regression-gate`. For a normal profile, inspect `REPORT.md`, the scenario's body checks, HTTP status, raw timing and threshold values. |
| Drops or achieved throughput below offered load | Compare allocated VUs, generator CPU, latency, and the target's counted requests. Inspect saturation on both sides. VU exhaustion or a delayed generator can cause drops without a target capacity limit. |
| p99 changes on a short run | Inspect the sample count and compare repeated runs under the same profile. Use larger valid samples within the controlled lab envelope if the tail matters. |
| Missing or zero-valued samples | Read report warnings and inspect `resources.json`. An unsupported metric or exited process can create gaps. A sampled zero means the collector observed zero at its resolution. |
| Baseline differs across hosts | Compare OS, CPU architecture, core counts, limits, source revision, workload and warm-up policy before interpreting latency differences. Shared CI runners can vary between executions. |
| Output directory already exists | Pick a new `--output` path to retain prior artifacts. |

Report output is evidence of the measured environment and workload. Keep the full effective profile, tool versions and collector provenance together when sharing results.
