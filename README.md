# <img src="src/evalforge/mark.svg" width="40" alt=""> EvalForge

**Test Intelligence. Measure Quality. Ship with Confidence.**

An average score can hide a broken JSON contract or a missed policy refusal. EvalForge keeps the response behind every score, matches cases across experiments and explains which release thresholds a candidate missed.

![Command Centre showing simulated experiments](docs/screenshots/command.png)

## Run locally

Use Python 3.12 in a writable directory. Installing dependencies requires a package index or local wheel cache. The complete offline workflow then runs without credentials or internet access.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install '.[dev]'
evalforge demo
evalforge ui
```

Open [the dashboard](http://127.0.0.1:8501). The demo creates three simulated experiments and selects the first as baseline. Each repeat adds another group and updates the baseline. To start without history, run just `evalforge ui` after installation. For the optional REST service, run `evalforge api` in a second activated terminal from the same directory. Stop either server with Ctrl+C.

## Follow a regression

1. Open **Regression Observatory** and compare the baseline with the improved simulation. Inspect the passing gate decisions. Switch to regressed and find the lost policy and JSON cases.
2. In **Response Inspector**, select the regressed run, filter to failed cases and open JSO-01. Compare the malformed output with the reference and field checks.
3. In **Experiment Lab**, preview Dispatch Lab 108 or import a [CSV or JSON dataset](docs/EVALUATION_METHODOLOGY.md). Create a prompt version and run a simulation. The provider profile controls simulated behavior. Each case specifies its scoring method.
4. Review the latest assessment in **Command Centre**. Use **Evaluation Reports** to browse history, download rows as CSV, save a complete JSON record or share a plain-text summary.

![Regression Observatory showing lost and improved cases](docs/screenshots/regression.png)

| Experiment setup | Response review | Reports |
|---|---|---|
| ![Experiment Lab](docs/screenshots/lab.png) | ![Response Inspector](docs/screenshots/inspector.png) | ![Evaluation Reports](docs/screenshots/reports.png) |

## Evaluation lifecycle

```mermaid
flowchart LR
  UI[Streamlit + Plotly] --> Service[Shared Python service]
  API[FastAPI + Pydantic] --> Service
  Service --> Snapshot[Dataset and prompt snapshot]
  Snapshot --> Provider[Offline or Gemini]
  Provider --> Score[Checks and optional judge]
  Score --> Store[(SQLite)]
  Store --> Comparison[Baseline and gates]
  Store --> Reports[Exports]
  Comparison --> UI
```

A run preserves its configuration and criterion-level evidence. Compare matching case IDs on identical ordered datasets. Defaults require 85% passing, at most 5 percentage points of decline, 90% schema compliance and no execution errors. Disable the schema floor for purely textual datasets. Missing required evidence blocks a pass. Gates are advisory and never deploy changes.

Read the [architecture and API guide](docs/ARCHITECTURE.md) and [evaluation methodology](docs/EVALUATION_METHODOLOGY.md) for schemas, scoring and limitations.

## Offline benchmark

| Simulated profile | Passed | Failed | Errors | Decision against baseline |
|---|---:|---:|---:|---|
| Baseline | 93 | 15 | 0 | Reference |
| Improved | 106 | 2 | 0 | PASS |
| Regressed | 69 | 39 | 0 | FAIL |

The measured run processed 324 simulated evaluations in 2.001426 seconds (161.88 cases per second). All 324 records survived reopening. The regressed candidate lost 34 previously passing cases and improved 10 others.

These figures measure synthetic fixtures and local processing. See [methodology and measurements](benchmarks/README.md) and [machine-readable results](benchmarks/results.json).

## Optional Gemini access

Set `GEMINI_API_KEY` in the process environment before launch. An example variable name is in `.env.example`. The application does not load dotenv files. Create a prompt with a model ID supported by your account. Select Gemini generation or the optional judge, check the disclosure and authorize a small run. Start with five cases. Each stage can make a request per case plus a bounded retry. The judge uses the saved model and sees references and responses. Live execution can incur charges and has only been tested with mocks.

Keep both services on localhost. Use synthetic or approved inputs. SQLite and downloaded reports contain plaintext inputs, responses and prompts. Keep secrets out of these fields. Model output is treated as data. Imports are size-limited, schema references are restricted, and spreadsheet formula prefixes are escaped in CSV. Use JSON for lossless exports. Review reports before sharing.

## Verification and scope

```bash
python -m pip check
ruff check .
ruff format --check .
python -m pytest -q
python benchmarks/run.py
```

The local application targets one operator and bounded synchronous jobs. Rules measure format, reference agreement and lexical overlap. They can miss valid paraphrases. A model judge also needs human review. Future work could add human adjudication, multi-run variance analysis and richer schema support.

[Release notes](docs/RELEASE-v1.0.0.md) · [Changelog](CHANGELOG.md) · [Portfolio notes](docs/PORTFOLIO.md) · [Local status](STATUS.md)
