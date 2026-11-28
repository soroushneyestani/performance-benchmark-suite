# ADR 0002: Report the measurement window and resource scopes separately

Accepted. Warm-up has its own arrival schedule with bounded grace, followed by measurement. Use measured HTTP attempts divided by configured scheduling seconds for achieved RPS, and record real elapsed time, k6 runtime and first-to-last completion span separately. Preserve raw time series for 5-second load/soak windows and stress-stage windows. Use k6's request-duration trend percentiles and cross-check counts rather than averaging percentiles.

Use Windows working set or Linux procfs RSS for native processes. Use Docker's container CPU and memory values for the Compose target and procfs for its k6 generator. Keep raw samples and label missing values. Include sampler overhead in the environment caveats. The comparison separates workload or environment changes from repeated-run variation.
