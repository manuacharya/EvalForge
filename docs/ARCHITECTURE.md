# Architecture

EvalForge runs as a single-user application. The Streamlit process and optional FastAPI process open the same SQLite file when launched from the same directory. Set `EVALFORGE_DB` to select another file. Use a persistent writable location. No queue, external database or model server is needed.

```mermaid
flowchart TD
  A[Streamlit] --> S[Store]
  B[FastAPI] --> S
  C[Demo CLI] --> S
  S --> D[(SQLite)]
  S --> E[Evaluate one case]
  E --> O[Offline profiles]
  E -. Explicit authorization .-> G[Gemini generation or judge]
  E --> V[Deterministic checks]
  S --> R[Summaries and gates]
  S --> F[CSV / JSON / text]
```

## Data and execution

- `models.py` defines the import format, criteria, prompts, budgets and gates. `seed.py` builds a reproducible fixture without network access. The SHA-256 fingerprint includes case order and all normalized case fields. Renaming a dataset leaves the fingerprint unchanged.
- `store.py` creates tables and enables foreign keys for every connection. Datasets own cases. Runs reference datasets and prompt versions and store independent prompt and configuration snapshots. Each result references a run and a case from the same dataset. Comparisons store metric pairs, changes, rules and decisions. Report records track generated formats and byte counts.
- Execution creates a running record and pending results atomically. Workers compute results while one writer commits batches of up to 32 offline responses or individual live results. Offline concurrency defaults to one and is capped at three per run. An exception escaping the loop finalizes the run as interrupted. Abrupt process termination may leave a running record with pending cases. Such records cannot pass gates or become baselines. Start a fresh run to retry.
- `engine.py` handles generation, validation and optional judging. The simulator uses references to isolate evaluation behavior. Live execution runs serially and stops at the first error. Each request has a 20-second SDK timeout and up to two attempts for selected transient failures.
- `analysis.py` recomputes detail summaries from rows. History uses the summary saved at finalization. `dashboard.py` and `api.py` use the same services. Queries return up to 100 recent items per list and 200 cases per run. Run history supports offsets.

## API walkthrough

Run `evalforge api`. Open the local interactive schema at `http://127.0.0.1:8000/docs`. Use `GET /datasets` and `GET /prompts` for identifiers. Submit a JSON body to `POST /runs` with the full fingerprint and integer prompt ID.

```json
{"dataset":"replace-with-fingerprint","prompt":1,"provider":"offline","profile":"baseline","workers":1}
```

The response contains the run ID after synchronous execution. A second client can query `GET /runs` and `GET /runs/{key}` during processing. Inspect individual results under `/runs/{key}/results/{case_id}`. Set a complete baseline via `POST /baseline/{key}`. Submit the following example to `POST /compare` or `POST /gates` with your actual run IDs.

```json
{"baseline":1,"candidate":2,"gates":{"critical":{"Policy":0.9},"minimum":0.85}}
```

Retrieve `GET /reports/{key}/json`, `csv` or `txt`. Use JSON for exact text and nested criteria. The API serves local clients without authentication. Keep it on loopback and avoid concurrent live submissions.
