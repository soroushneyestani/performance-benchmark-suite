# Reproducing and comparing benchmarks

Use a clean source checkout, Go 1.27.4 and Python 3.13. The project-local installer fetches the official k6 2.4.0 archive for Windows or Linux x86-64 and verifies its pinned SHA-256 before extracting the executable. Compose mode additionally requires Docker Engine 28 or later and the Compose plugin. It uses a digest-pinned Go build image and records Go, Docker and Compose versions and container resource limits for each run. [k6 2.4.0 release assets](https://github.com/grafana/k6/releases/tag/v2.4.0)

## Repeat the same profile

Run these commands from the repository root on Windows PowerShell. Use fresh output directories for each run. The launcher creates a fresh owned target for each invocation and stops it when the run ends.

```powershell
pwsh -File scripts/verify.ps1
$k6 = python -X utf8 -B scripts/install_k6.py
python -X utf8 -B -m bench.run profiles/load.json --k6 $k6 --target-binary bin/target.exe --output bin/runs/load-a
python -X utf8 -B -m bench.run profiles/load.json --k6 $k6 --target-binary bin/target.exe --output bin/runs/load-b
python -X utf8 -B -m bench.compare bin/runs/load-a/report.json bin/runs/load-b/report.json
```

The native Linux command uses `bin/target` in place of `bin/target.exe`. The [README](../README.md) shows the full reference suite and Compose options. To compare load levels, copy `profiles/load.json`, change the `name` and `rate` within the allowed limits, and run against a fresh directory. Compare the returned report with a baseline using `bench.compare`. For a stress or soak profile, keep each corresponding JSON profile and report together.

## Read the comparison

The CLI uses the first report as its baseline. Reports from compatible environments and request settings include absolute and percentage changes in achieved requests per second, error-rate fraction and latency percentiles. A zero baseline yields `null` percentage change. Reports with different rate, duration, VU or phase schedules can be compared descriptively. Changed settings can explain the observed differences. Incompatible environments or requests produce side-by-side measurements without arithmetic deltas.

Repeats with matching source, tooling, environment and workload report the median and range of their per-run statistics. The median of per-run p95 values describes the collection of per-run p95 values. A pooled request percentile would require combining the individual request samples. A small change across two measurements is insufficient to infer a regression. Consider repeat variability, total sample size, errors, dropped iterations and resource pressure. [Metric definitions](METRICS.md) · [Resource monitoring](RESOURCE_MONITORING.md)

## Preserve the run context

Keep the report, k6 summary and raw points, resource samples and effective configuration. Record the Git revision and dirty flag, suite, target and k6 versions, target binary digest or image ID, startup environment, timing, synthetic fixture seed and payload, request timeout, CPU architecture and logical core count. Keep the same mode, limits, warm-up protocol and dependencies when comparing revisions. A run from a ZIP without `.git` has a source checksum available for comparison, while its runtime metadata cannot verify a Git revision automatically. Record the verified archive commit alongside such a run.

Use the source package's `SHA256SUMS.txt` to check the downloaded ZIP. On Windows, `Get-FileHash -Algorithm SHA256 <zip>` prints its digest. On Linux, run `sha256sum -c SHA256SUMS.txt` from the directory containing the ZIP. The package's source verifier compares the archive inventory and file contents to the intended Git object. A checksum authenticates content against the supplied digest and does not identify who supplied it. Retain the trusted release evidence separately.

Benchmark repeatability means that the workload and measurement procedure can be re-created. Timing still varies with runner contention, OS scheduling, CPU frequency, logging and sampling overhead. Shared CI runners provide reproducible execution and evidence of the test contract. Treat their performance figures as observations of this workload in its recorded environment.
