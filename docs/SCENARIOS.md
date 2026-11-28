# Load, stress and soak scenarios

Each iteration sends one real HTTP request to an isolated Go process. The default fixture uses seed `1729` and name `fixture_alpha`. On `/work`, the service applies 16 SHA-256 rounds, encoding each intermediate digest as lowercase hex. The client verifies the final digest, seed, fixture name and status. The fixture fixes the workload input while operating-system scheduling and timing still vary between runs.

| Profile | Warm-up | Measurement | Offered rate | VU cap | Question |
| --- | ---: | ---: | --- | ---: | --- |
| `load` | 2 s | 8 s | 12 iterations/s | 4 | What latency, throughput and errors does this input produce at a steady rate? |
| `stress` | 2 s | 15 s | 10 → 20 → 45 → 10 iterations/s with plateaus | 8 | Does latency rise or throughput fall as the rate increases, and does the final stage recover? |
| `soak` | 2 s | 20 s | 12 iterations/s | 4 | Do throughput, latency, errors or resource use change across this short sustained window? |

## Run a profile

```powershell
pwsh ./scripts/verify.ps1
$k6 = python -B scripts/install_k6.py
python -B -m bench.run profiles/load.json --k6 $k6 --target-binary bin/target.exe --output bin/run-load
python -B -m bench.run profiles/stress.json --k6 $k6 --target-binary bin/target.exe --output bin/run-stress
python -B -m bench.run profiles/soak.json --k6 $k6 --target-binary bin/target.exe --output bin/run-soak
```

Use `bin/target` on Linux. Each command produces an independent run directory with `REPORT.md`, `report.json`, raw k6 output and sampled process or container resources.

## Open and closed workloads

The steady profiles use k6 `constant-arrival-rate`. Stress uses `ramping-arrival-rate`. Both are open models. The rate specifies scheduled work independently of how quickly earlier iterations complete. VUs provide execution capacity. If all VUs are busy, k6 records a dropped iteration. This metric does not indicate that the target received a request.

A closed model such as `constant-vus` schedules the next iteration only after a VU finishes its current one. Slower responses can reduce achieved throughput while the VU count remains fixed. Read the rate, available VUs and achieved throughput together when interpreting an open-model run. The current suite supplies open-model profiles and uses closed models as a comparison concept. [Grafana k6 workload models](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/)

## Read the load report

Start with measured attempts, errors, p50/p95/p99, the observed measurement span and dropped iterations. Throughput is the number of measured attempts divided by the configured measurement window. Warm-up uses a separate scenario and its own graceful stop window. The nominal offered count describes the schedule and actual counts can differ at scheduling boundaries.

## Read stress stages

| Stage | Duration | Offered rate (iterations/s) |
| --- | ---: | --- |
| First ramp | 2 s | 10 → 20 |
| Moderate plateau | 3 s | 20 |
| Second ramp | 2 s | 20 → 45 |
| Peak plateau | 3 s | 45 |
| Recovery ramp | 2 s | 45 → 10 |
| Recovery plateau | 3 s | 10 |

Look for rising latency or errors at the peak, throughput below offered load and a return toward the low-rate response at recovery. Check drops and generator CPU before attributing a throughput deficit to the target. Compare steady plateaus when interpreting the cost of a sustained rate. If the evidence shows no saturation, report that no saturation point was observed within the tested limits.

## Read soak intervals

Load and soak group measurements in five-second bins by iteration start. Inspect throughput, latency and errors across the bins, then compare process memory and CPU samples to the same measurement period. A short soak can reveal obvious changes in the sampled window. Initial growth may reflect runtime initialization or allocator behavior. Multi-hour stability and a memory-leak diagnosis require a separately controlled study and reproducible evidence.
