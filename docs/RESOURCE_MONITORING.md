# Resource monitoring

The launcher samples the synthetic target and the k6 process separately. `resources.json` contains per-sample elapsed times, component, collector and observed values. `report.json` preserves this series and groups its sample means and maxima by component and collector. Those extrema are maxima of the sampled points.

| Mode | Target measurement | k6 measurement | Nominal sample interval |
|---|---|---|---:|
| Native Windows | Win32 process CPU time and working set | Same collector, separate process | 0.5 s |
| Native Linux | `/proc/<pid>/stat` process CPU time and resident pages | Same collector, separate process | 0.5 s |
| Linux Compose | `docker stats --no-stream` for the single owned container | Linux process CPU time and resident pages | 2 s |

Native CPU usage divides the change in user plus system CPU time by elapsed monotonic wall time. In this scale, 100% corresponds to one busy logical core. A multithreaded process can exceed 100%. The first native sample has no CPU delta. Windows working set and Linux RSS describe resident memory using platform-specific accounting. They cannot be relied on for byte-for-byte cross-platform comparison.

Compose reports Docker's container CPU percentage and the memory usage emitted by its CLI, recorded as `cgroup_memory_bytes`. The Docker CLI uses cache-adjusted memory usage on Linux. This field describes the container's memory accounting and can include more than the Go process. The launcher records actual CPU, memory and PID limits from the container configuration. The k6 process runs on the host and its utilization is reported separately. [Docker stats](https://docs.docker.com/reference/cli/docker/container/stats/)

## Analyze resource observations

1. Check `resource_interval_seconds` and the sample timestamps. A delayed process query or Docker call can move sample boundaries. Samples cover k6's process lifetime including warm-up. The per-sample elapsed clock starts when the sampler is created.
2. Inspect the collector and values. `null` means a value was unavailable, for example because a process exited just before the sampling call. The aggregate skips missing values. A measured zero remains zero.
3. Compare the target and generator series against the [workload metrics](METRICS.md). A short utilization spike and a long high plateau warrant different interpretations. Sampling can miss brief peaks, and the Docker and native values have different collection windows.
4. Inspect repeated observations before attributing a bottleneck or memory growth. A stable target CPU series plus dropped iterations warrants checking available VUs and generator resources. A growing RSS series can reflect allocator behavior, object retention, or workload changes. A short soak alone cannot distinguish those mechanisms.

Resource collection shares the benchmark environment. Native API queries, Docker CLI sampling, JSON output and scheduling all have costs. For comparisons, keep the collector and environment consistent and acknowledge host contention. Compare Compose runs with the same limits and runtime. Neither the target process nor k6's process metrics track other services on the host.
