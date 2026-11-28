# Benchmark contract

Run load, stress, and soak profiles with real k6 HTTP requests against a newly started synthetic Go service. The input is a validated JSON profile. The outputs are raw points and summarized results with effective configuration, source revision, timing, latency percentiles, measured throughput, correctness errors, dropped iterations, thresholds, and separate service and generator resource samples.

The launcher owns target startup, identity verification, cleanup, and output paths. It accepts only its newly started IPv4 loopback target. The synthetic workload is deterministic by seed and fixture. Configure at most 20 VUs, 100 scheduled iterations per second and 300 scheduled seconds including warm-up. Timeouts and grace periods have explicit limits. No redirects, public traffic, production benchmarks, or third-party targets are supported.

Required verification includes genuine load, stress and soak runs, repeat measurements, controlled HTTP failure and threshold violations, URL rejection, native Windows execution and Ubuntu Compose. GitHub Actions verifies main and the release tag. Release publication requires separate review of the benchmark and package evidence.
