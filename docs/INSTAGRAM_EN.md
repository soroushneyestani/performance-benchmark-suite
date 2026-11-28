# Instagram caption

What happens when an API receives more traffic?

Performance Benchmark Suite runs bounded load, stress, and soak experiments with Grafana k6 and a synthetic Go service. Each run records p50, p95, and p99 HTTP latency, achieved throughput, correctness errors, and dropped iterations. It also measures the service and load generator separately, so their resource use can inform the diagnosis.

A controlled 503 response exercises the failure gate. Repeat runs make the variation visible, and the JSON and Markdown reports keep the workload and evidence together.

#PerformanceTesting #GrafanaK6 #GoLang #SoftwareEngineering #Observability
