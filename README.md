# Performance Benchmark Suite

Run controlled load, stress and soak benchmarks against an isolated synthetic HTTP service. Each execution captures latency distributions, request counts, errors, offered versus achieved rate, dropped iterations and separate target and generator resource observations.

## Quick start

Install Go 1.27.4, Python 3.13, and PowerShell if you want to use the verifier. The portable k6 installer supports Windows and Linux on x86-64. It verifies the official 2.4.0 archive before extracting the executable into the checkout.

```powershell
$k6 = python -B scripts/install_k6.py
New-Item -ItemType Directory -Force bin | Out-Null
go build -trimpath -o bin/target.exe ./cmd/target
python -B -m bench.run profiles/load.json --k6 "$k6" --target-binary bin/target.exe --output bin/my-load
Get-Content bin/my-load/REPORT.md
```

On Linux, use `mkdir -p bin`, build to `bin/target`, and assign `k6="$(python -B scripts/install_k6.py)"`. Replace the profile with `profiles/stress.json` or `profiles/soak.json` and choose a new output directory for each run. The launcher starts the service on a free loopback port, verifies its health, runs k6, and cleans up the service it started.

```powershell
pwsh -File scripts/verify.ps1 -Integration
```

With Docker Engine 28 or later on Linux, add `-Compose` to build and test the same service under container limits. The integration run uses load, repeat load, stress, soak, expected HTTP 503, and a failing correctness threshold. It treats k6 exit 99 for the last case as an expected verification outcome.

## Results

Read `REPORT.md` and `report.json` in the selected output directory. Each run also keeps the effective configuration and environment in `metadata.json`, original k6 output in `summary.json` and `points.ndjson`, and OS/container samples in `resources.json`. Run `python -B -m bench.compare <baseline>/report.json <candidate>/report.json` for a descriptive comparison.

The suite benchmarks its own synthetic loopback service. The 20-second soak describes behavior during that interval; synthetic workload results cannot establish enterprise application capacity or long-term stability. See [benchmark results](docs/BENCHMARK_RESULTS.md), [measurement boundaries](docs/METRICS.md), [resource monitoring](docs/RESOURCE_MONITORING.md), and [troubleshooting](docs/TESTING.md).

[Documentation index](docs/README.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
