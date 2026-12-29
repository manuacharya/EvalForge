# EvalForge 1.0.0

Prepared for manual publication. The release includes a self-contained offline demonstration, optional Gemini integrations, FastAPI, five Streamlit views, SQLite persistence, saved comparisons, advisory gates and CSV, JSON and text exports.

## Local verification

The Python 3.12 package was built from a clean Git worktree and installed into an isolated environment using locally cached dependencies. Verification covers version metadata, imports, dependency consistency, Ruff and the offline test suite. See [status](../STATUS.md) for the final result.

Chrome exercised dataset selection, experiment execution, history, failed JSON inspection, comparisons, passing and failing gates, and downloads in all three formats. The [screenshots](screenshots/) show the live local dashboard using simulated records. The [benchmark](../benchmarks/README.md) records one bounded offline run.

## Operating limits

- Single-user loopback service. No access control or encryption at rest.
- Up to 200 cases per run, 10 with live services. Live Gemini generation and judging have mock coverage only. Confirm model availability, credentials and billing before authorizing live use.
- Imported structured schemas support flat objects. Lexical scores can disagree with human reviewers.
- Unexpected process termination can leave pending records. Incomplete runs cannot supply passing evidence.
- Hosted CI has not run. Package dependencies have compatibility ranges and installations may resolve different versions over time.

## Owner publication checklist

1. Review the clean local history, screenshots and benchmark evidence.
2. Create the repository and configure its remote when ready.
3. Create the final v1.0.0 tag and push the branch and tag.
4. Check the hosted workflow, then publish the release using these notes.
