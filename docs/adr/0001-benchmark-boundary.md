# ADR 0001: Separate load generation from target, orchestration, and analysis

Accepted. Pin Grafana k6 2.4.0 for arrival-rate schedules, trend summaries, thresholds and raw metric points. Use Go 1.27.4 for a synthetic target with no external modules. Use Python 3.13 standard library for orchestration, reporting and packaging. Test native Windows and Ubuntu 24.04 with a pinned Go build image for Compose. Keep k6 and Go distributions out of the source ZIP.

A custom load generator would duplicate k6 scheduling and statistics. The suite instead fixes the endpoint and isolates the process it starts, validates workload bounds, labels warm-up, and distinguishes offered rate, achieved throughput and resource observations. The stress progression remains within the same limits even when no saturation is visible.
