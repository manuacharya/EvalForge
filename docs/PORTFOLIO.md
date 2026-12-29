# Portfolio notes

## Project summary

EvalForge tests a change to an AI application against a fixed set of cases. An operator can trace a gate failure back to an individual answer and its validation checks. The included synthetic data makes the demonstration reproducible without sending content to a model.

## Evidence-based résumé bullets

- Built a Python evaluation service and five interactive dashboard views for dataset validation, experiment tracking, response inspection and regression analysis.
- Implemented deterministic scoring across nine task categories and demonstrated detection of 34 lost passes in a deliberately degraded simulation.
- Verified persistence of 324 simulated evaluations across three experiments and reconciled CSV and JSON exports with SQLite results.

## Interview topics

- Why can 34 individual regressions produce a net loss of only 24 passes? Ten other cases improved.
- Why fingerprint the ordered dataset? Selection limits and simulation faults depend on case order.
- How does a failed generation differ from an incorrect answer? The execution status, available evidence and gate eligibility differ.
- How would human review validate a judge rubric? Start with a blind sample, compare per-criterion agreement and investigate disagreements.
- What would change for multiple users? Consider authentication, authorization, isolated data, request budgets, durable job ownership and stronger concurrency controls.

The [benchmark](../benchmarks/README.md) covers local processing. No claims about live model quality, cost savings or production scale follow from it.
