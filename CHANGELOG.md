# Changelog

## v0.1.0

- Added bounded k6 load, ramp-and-recovery stress and short soak profiles for an isolated synthetic Go target.
- Added per-run latency, throughput, error, dropped-iteration and separate component resource reports.
- Added repeat-run comparison, controlled failure and threshold-gate verification, reproducible source packaging, and CI.
- Verified k6 summary statistics against raw samples and qualified recorded zero-duration observations. Captured the Go toolchain in benchmark metadata and tightened ZIP and Compose provenance.
