# Benchmark results

These observations describe bounded tests of the synthetic loopback service. The reference environment was Windows 11 AMD64 (Intel Core i5-13500H, 16 logical CPUs) or Ubuntu 24.04 AMD64 (2 logical CPUs, Docker Engine 28.0.4, Compose 2.38.2). Both used Go 1.27.4 and k6 2.4.0. Python versions were 3.13.1 and 3.13.17, respectively. The original baseline and public release runs are distinct datasets. See the release's verification reports for the exact public source SHA, actual runner measurements, reproducibility receipts and downloadable evidence. [Release evidence](RELEASE_EVIDENCE.md)

| Reference environment | Profile | Measurement s | HTTP attempts | Achieved requests/s | p50 / p95 / p99 / mean (ms) |
| --- | --- | ---: | ---: | ---: | --- |
| Windows native | Load | 8 | 97 | 12.125 | 0.000† / 1.634 / 5.756 / 0.450 |
| Windows native | Stress | 15 | 374 | 24.933 | 0.000† / 1.302 / 5.197 / 0.291 |
| Windows native | Soak | 20 | 240 | 12.000 | 0.341 / 2.110 / 7.463 / 0.624 |
| Ubuntu Compose | Load | 8 | 97 | 12.125 | 0.433 / 0.477 / 0.515 / 0.437 |
| Ubuntu Compose | Stress | 15 | 375 | 25.000 | 0.355 / 0.476 / 1.183 / 0.383 |
| Ubuntu Compose | Soak | 20 | 241 | 12.050 | 0.432 / 0.482 / 0.914 / 0.446 |

The six reference runs recorded zero unexpected errors and zero dropped iterations. Throughput divides attempts by the configured measurement window. The 2-second warm-up in each row is excluded. Use the disclosed result windows and raw records to interpret discrete scheduler differences.

† Windows k6 recorded literal zeros for 59/97 Load samples and 276/374 Stress samples. The measured custom trend equaled the built-in `http_req_duration` samples in milliseconds, and independent replay reproduced the original percentiles and mean. This is a timing granularity limitation. The equal recorded timestamps do not establish physical zero latency, and these observations do not determine a fixed minimum measurable elapsed time. The raw values remain intact. [k6 HTTP timings](https://github.com/grafana/k6/blob/v2.4.0/lib/netext/httpext/tracer.go#L295-L348) · [Windows timestamp behavior](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)

## Stress progression

| Stage | Seconds | Offered iterations/s | Windows achieved requests/s | Ubuntu achieved requests/s |
| --- | ---: | --- | ---: | ---: |
| Rise | 2 | 10 → 20 | 14.500 | 14.500 |
| Hold | 3 | 20 | 20.000 | 20.000 |
| Rise | 2 | 20 → 45 | 32.500 | 32.500 |
| Peak | 3 | 45 | 45.000 | 45.000 |
| Fall | 2 | 45 → 10 | 27.500 | 27.500 |
| Recovery | 3 | 10 | 10.000 | 10.333 |

The launcher allocated eight VUs. Arrival rate and VU capacity express different workload constraints. No saturation point was observed within the tested load envelope.

## Resource scope and soak limits

During Stress, the Windows target and k6 generator sampled peaks of 3.145% and 12.545% CPU, with an 11.406 MiB target working set. Ubuntu peaks were 0.900% and 4.000% CPU, with 3.969 MiB of target container memory. CPU uses one logical core as 100%. The Windows process and Ubuntu container memory measurements use different accounting. Nominal sample intervals were 0.5 s and 2 s. Brief peaks can occur between samples.

The 20-second soak characterizes only the observed interval. It cannot establish multi-hour or multi-day stability, absence of a memory leak, production readiness, or real application capacity. Shared runners can change observed latency even for identical profiles. [Resource monitoring](RESOURCE_MONITORING.md) · [Reproducibility](REPRODUCIBILITY.md)
