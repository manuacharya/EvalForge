# Offline benchmark

Run `python benchmarks/run.py` from the repository root after installing the project. This writes [results.json](results.json). The table records one measured run. Update it if publishing new measurements.

| Measurement | Observed |
|---|---:|
| Cases per experiment | 108 |
| Experiments | 3 |
| Executions | 324 |
| End-to-end seconds | 2.001426 |
| Executions per second | 161.88 |
| Median processing time (ms) | 0.017486 |
| P95 processing time (ms) | 0.265442 |
| Process peak RSS (MiB) | 206.28 |
| Passed / failed / errors | 268 / 56 / 0 |
| Rows verified after reopening | 324 |

| Simulated profile | Passed | Failed | Errors | Improvements | Regressions | Gate |
|---|---:|---:|---:|---:|---:|---|
| Baseline | 93 | 15 | 0 | — | — | Reference |
| Improved | 106 | 2 | 0 | 15 | 2 | PASS |
| Regressed | 69 | 39 | 0 | 10 | 34 | FAIL |

## Method

The script initializes a temporary SQLite database and the synthetic dataset before timing. A monotonic clock covers the demo function including prompt registration, dataset reads, single-worker generation and scoring, database writes, baseline selection and two assessments. Throughput divides all 324 executions by that elapsed time.

The script reopens the database after timing and checks stored records, baseline selection, completion and gate decisions. Individual processing times span generation through scoring inside the worker. They exclude storage and orchestration. P95 uses nearest rank. Peak RSS uses the Linux process high-water mark including imports and verification.

## Limitations

This is a bounded functional benchmark under shared system load, including concurrent package installation. Disk synchronization, scheduling and timer resolution affect results. A single observation cannot establish a performance guarantee. All output is simulated. No network inference, API prices, live model latency or real model accuracy are measured.
