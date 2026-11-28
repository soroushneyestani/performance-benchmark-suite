# Correctness and performance gates

The k6 script checks the HTTP status and synthetic response structure for every iteration. A `/work` response must contain the fixture name, seed and correct digest. A controlled `/failure` response must carry the documented error code. When `expected_status` is `503`, k6 classifies that status as expected and the body check still applies. An unexpected status, transport error or incorrect body causes a failed outcome.

Only measurements after warm-up contribute to the following gates. Every included attempt contributes one sample to `bench_errors` and `bench_latency`.

| Metric | Threshold | Meaning |
| --- | --- | --- |
| `bench_requests` | `count>0` | k6 recorded at least one measurement attempt. |
| `bench_errors` | `rate<=max_error_rate` | The fraction of failed outcomes stayed within the configured limit. |
| `bench_latency` | `p(95)<=max_p95_ms`, `p(99)<=max_p99_ms` | Client-side HTTP durations stayed within both percentile limits. |

The error rate is the number of failed outcomes divided by measured attempts. Dropped iterations record work k6 could not start and stay separate from HTTP outcomes. A profile can pass the configured thresholds with drops. Inspect both signals before drawing conclusions about target capacity.

## Verify the expected failure

```powershell
pwsh ./scripts/verify.ps1
$k6 = python -B scripts/install_k6.py
python -B -m bench.run profiles/controlled-failure.json --k6 $k6 --target-binary bin/target.exe --output bin/run-expected-503
python -B -m bench.run profiles/regression-gate.json --k6 $k6 --target-binary bin/target.exe --output bin/run-regression-gate
if ($LASTEXITCODE -ne 99) { throw 'Expected k6 threshold failure (99)' }
```

The first profile expects HTTP 503 and should pass. The second calls the same endpoint while expecting HTTP 200. It should record 100% failed outcomes and fail the `rate<=0` gate. Its exit code 99 verifies the negative test. The benchmark report records this benchmark outcome as `threshold_failed`. Initialization, target or report errors are separate unsuccessful runs and should be investigated.

Read the generated `summary.json` for k6's original metric and threshold data and `REPORT.md` for the interpreted results. [k6 custom summary API](https://grafana.com/docs/k6/latest/results-output/end-of-test/custom-summary/)
