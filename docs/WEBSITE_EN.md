# Performance Benchmark Suite

Performance Benchmark Suite runs repeatable load, stress, and soak experiments against a synthetic HTTP service. It records what the scheduler offered, what the service received, how long responses took, and how the service and load generator consumed resources. I built it to make those measurements traceable from a JSON profile to real requests and evidence.

## Design

Each run starts a fresh Go service on an IPv4 loopback port. The Python launcher checks the service version and an ephemeral run token before starting Grafana k6. The service computes a deterministic digest from a seed and fixture identifier. k6 checks that digest and the response shape alongside the HTTP status. An explicit failure endpoint makes the correctness gate testable with controlled 503 responses.

The suite uses k6's open arrival model. A load profile schedules work at a steady rate. Stress proceeds through bounded ramps and plateaus before returning to its starting rate. A short soak holds the rate and reports measurements in time windows. Each profile records its budget, including virtual users, warm-up, duration, timeout, and acceptance thresholds. The launcher limits all benchmark requests to the test service it started.

## What the reports show

The Markdown and JSON reports combine k6's aggregate metrics with tagged time-series samples. Warm-up is tracked separately. The report gives p50, p95, and p99 HTTP duration, measured request attempts per second, correctness errors, and dropped iterations. It also reports how many requests the server counted, which helps identify discrepancies between the client's view and received traffic.

The resource sampler observes the target and the load generator separately. Windows and Linux can report process CPU and memory. A Compose run collects target container measurements through Docker while continuing to sample k6 as a host process. The report records the source revision, effective configuration, start and end times, environment, and resource measurement source.

These details matter when interpreting stress. If scheduled work starts dropping, check available VUs and generator CPU as well as the target's latency and CPU. If throughput keeps up with every tested step, report the tested range and the absence of an observed saturation point within it. Compare repeated runs under the same conditions to see the measurement range before describing a difference as a regression.

## Verification

Automated checks exercise configuration bounds, target restrictions, deterministic fixture handling, and result validation. Real integration runs cover load, repeated load, stress, soak, an expected 503, and an unexpected 503 that triggers a nonzero threshold exit. The [benchmark results](BENCHMARK_RESULTS.md) record the tested environments and measured observations. The [learning guide](LEARNING_FA.md) gives commands and a practical interpretation exercise in Persian.

The short reference soak demonstrates time-based reporting. Longer-lived service behavior requires longer observations and comparable infrastructure. The synthetic fixture and local network make the workload easy to reproduce. Timing still varies with host scheduling and background activity.
