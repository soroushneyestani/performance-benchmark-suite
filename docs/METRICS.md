# Reading benchmark results

The launcher saves k6's `handleSummary()` object in `summary.json` and its timestamped JSON output in `points.ndjson`. The report validates the counts, extracts actual threshold decisions, and combines those artifacts with `metadata.json` and `resources.json`. The human-readable result is `REPORT.md`. Use `report.json` for analysis and archival. [k6 custom summary](https://grafana.com/docs/k6/latest/results-output/end-of-test/custom-summary/) · [k6 JSON output](https://grafana.com/docs/k6/latest/results-output/real-time/json/)

## Latency and correctness

`latency_ms` contains p50, p95, p99, mean, minimum and maximum for the measured requests. p50 is the median. p95 and p99 describe the upper tail. A short run can produce real measurements while still providing too few samples to characterize that tail reliably. Inspect `requests.measurement` before interpreting any percentile.

The trend measures the client HTTP duration reported by k6 for each request. It covers sending, waiting and receiving. Connection setup and DNS are separate k6 timings. Iteration duration also includes non-HTTP work in the scenario. The suite does not instrument server-only processing time. [k6 built-in HTTP metrics](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/#http-specific-built-in-metrics)

The report replays the full measurement population from raw milliseconds, using linear interpolation at `(n - 1) × p/100` to check the k6 summary percentiles and checking mean, minimum, and maximum. `zero_duration_samples` counts original k6 zeros. A recorded zero gives no usable elapsed time for that request. Retaining it preserves the observed distribution and makes the timing limitation visible.

`successful_latency_ms` and `failed_latency_ms` separate durations by application checks. An empty cohort appears as `null`. Each check evaluates the expected status and response body. The controlled-failure profile expects a structured HTTP 503. Its companion negative profile expects the success response and therefore records errors against the same failure endpoint. Transport failures and incorrect content count as errors.

## Throughput and time windows

| Report field | Meaning |
|---|---|
| `requests.measurement` | HTTP attempts from measured iterations, cross-checked against raw HTTP metrics and the summary. |
| `requests.warmup` | HTTP attempts attributed to the warm-up scenario. |
| `requests.successful`, `requests.failed` | Attempts classified by application checks. These counts sum to `measurement`. |
| `requests.with_http_response`, `requests.without_http_response` | Attempts that received an HTTP status and attempts with k6 status `0`, respectively. |
| `requests.target_received_all_phases` | The change in the service's workload request counter across warm-up and measurement. |
| `requests.nominal_offered_iterations` | The integral of configured rate over the measurement window. For a ramp, use the average of its start and end rates multiplied by its duration. |
| `requests.observed_scheduled_iterations` | Measured attempts plus measurement drops where their phase is known. |
| `requests.measurement_dropped_iterations` | Iterations k6 could not start in the measured scenario. `null` means drops lack reliable phase attribution. |
| `requests.achieved_rps` | Measured attempts divided by configured measurement duration. |
| `requests.error_rate` | Failed checks divided by measured attempts as a fraction in `[0, 1]`. |
| `peak_active_vus_all_phases` | Maximum observed active VUs from k6's full-run gauge. |

Offered rate is a scheduling target. Count differences can arise from discrete scheduling, dropped iterations or interruption. Compare target and k6 counts to confirm receipt independently. The throughput denominator excludes warm-up and any gap before measurement. Requests assigned to the measurement scenario may complete during graceful stop. `timing` records the configured window, observed first-to-last completion span, k6's full test duration and launcher elapsed time so users can distinguish them.

`timeline` assigns each measurement iteration to its start-time bucket. Load and soak use five-second buckets with a shorter final bucket when required. Stress uses the configured stage durations. Each bucket records offered rate endpoints, scheduled-window throughput, errors and linear-interpolated percentiles from its raw latency observations. Bucket percentiles can be particularly sensitive to small sample counts. Use full-run k6 trend statistics for the measured workload as a whole.

## Pass, fail and uncertainty

`thresholds` records the actual k6 outcome of each count, latency and error-rate expression. `outcome` is `passed` for exit 0 or `threshold_failed` for exit 99. A threshold-failure artifact is a valid report and a failed benchmark. A test harness can accept an intentional threshold failure as evidence that the gate worked. Process errors and incomplete metrics cannot produce a valid report.

Dropped iterations show scheduling or VU pressure. Higher latency at the target can keep VUs busy and a saturated generator can fall behind too. Examine the timeline, error rate, target count, active VUs and [resource observations](RESOURCE_MONITORING.md) together before attributing cause. Short soak runs can reveal immediate instability. Sustained service reliability and memory growth require longer, repeated observations under representative conditions.
