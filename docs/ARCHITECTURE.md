# Architecture

```mermaid
flowchart LR
    profile["JSON profile"] --> launcher["Python launcher"]
    launcher --> target["Owned Go service"]
    launcher --> k6["Pinned k6 process"]
    k6 -->|"HTTP on literal loopback"| target
    target -->|"authenticated request count"| launcher
    k6 -->|"summary and points"| report["Report validator"]
    sampler["Process and container samples"] --> report
    launcher -->|"effective configuration and provenance"| report
    report --> output["JSON and Markdown"]
    output --> compare["Descriptive comparison"]
```

`bench/config.py` validates the profile and calculates schedule bounds. `bench/run.py` starts an owned target and probes it before k6 runs. `scenarios/benchmark.js` schedules the workload, checks status and deterministic response values, and passes measured points and thresholds to k6. `bench/resources.py` samples target and generator separately. `bench/report.py` reconciles counts and thresholds and builds report windows. `bench/compare.py` evaluates compatibility and displays descriptive changes.

The Go service uses the standard HTTP server with bounded requests. `POST /work` hashes an ASCII fixture and seed through 16 SHA-256 rounds and returns the reproducible hex result. `GET /failure` returns a controlled 503. The launcher counts received work through an authenticated stats route. A short-lived token is scoped to the run, supplied to owned processes, and omitted from reports.

Compose uses one read-only nonroot target, an ephemeral host port bound to loopback, a health check, and CPU/memory/PID limits. Each benchmark controls a dedicated Compose project. Cleanup addresses only that project.

See [engine and responsibility boundary](adr/0001-benchmark-boundary.md) and [measurement decisions](adr/0002-measurement.md).
