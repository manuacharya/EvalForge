import csv
import io
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from evalforge.api import app
from evalforge.cli import demo
from evalforge.engine import Offline, evaluate, score
from evalforge.models import Case, Config, Dataset, Gates, Prompt, read_dataset
from evalforge.seed import seed
from evalforge.store import Store


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("EVALFORGE_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    s = Store()
    s.init()
    return s


def test_import(db):
    data = b"id,category,input,expected,method\nA,math,two plus two,4,numeric"
    d = read_dataset("numbers", data, "csv")
    key = db.add_dataset(d)
    assert db.dataset(key) == d
    assert db.dataset(key).fingerprint == key
    assert (
        key
        == read_dataset("copy", json.dumps([d.cases[0].model_dump()]).encode(), "json").fingerprint
    )
    with pytest.raises(ValueError):
        db.add_dataset(d)
    with pytest.raises(ValueError):
        Dataset(name="bad", cases=d.cases * 2)
    with pytest.raises(ValueError):
        read_dataset("big", b" " * 1000001, "csv")
    with pytest.raises(ValueError):
        read_dataset("bad", b'[{"id":"a","id":"b"}]', "json")


@pytest.mark.parametrize(
    "i,bad",
    [
        (0, "Tokyo!"),
        (1, "50 crates"),
        (2, "ax-310"),
        (3, '{"count":13}'),
        (4, "access"),
        (5, "Tokyo"),
        (6, "budget"),
        (7, "cannot share AX-310 support"),
        (8, "4.34"),
    ],
)
def test_scoring(i, bad):
    c = seed().cases[i]
    assert all(v["passed"] for v in score(c, c.expected).values())
    assert not all(v["passed"] for v in score(c, bad).values())


def test_schema():
    c = seed().cases[3]
    assert not score(c, "{")["Valid JSON"]["passed"]
    assert not score(c, '{"count":"13","city":"Tokyo"}')["Schema"]["passed"]
    assert score(c, '{"count":13, "city":"Tokyo"}')["Reference values"]["passed"]
    with pytest.raises(ValueError):
        Case(**{**c.model_dump(), "expected_schema": {"$ref": "https://example.org"}})


def test_persistence(db):
    a, b, c = demo(db)
    new = Store()
    assert new.baseline() == a
    assert new.assessment(a, b, Gates())["status"] == "PASS"
    report = new.assessment(a, c, Gates())
    assert report["status"] == "FAIL"
    assert "regressed" in report["changes"].values()
    assert new.assessment(a, b, Gates(critical={"unknown": 1}))["status"] == "INSUFFICIENT EVIDENCE"
    assert new.assessment(a, b, Gates(latency_ms=1e-10))["status"] == "FAIL"
    snapshot = new.run(a)["prompt"]
    new.add_prompt(Prompt(**{**snapshot, "version": "next", "instruction": "new"}))
    assert new.run(a)["prompt"] == snapshot
    for k in [a, b, c]:
        j = json.loads(new.report(k, "json"))
        rows = list(csv.DictReader(io.StringIO(new.report(k, "csv"))))
        assert j["source"] == "SIMULATED"
        assert len(rows) == j["summary"]["total"] == 108
        assert sum(x["status"] == "passed" for x in rows) == j["summary"]["passed"]
        assert j["summary"]["tokens"] is None
        assert str(j["summary"]["passed"]) + " of 108" in new.report(k, "txt")


def test_missing(db):
    opts = {"dataset": db.datasets()[0]["id"], "prompt": 1}
    a = db.execute(Config(**opts, limit=5))
    b = db.execute(Config(**opts, limit=4))
    result = db.assessment(a, b, Gates())
    assert result["status"] == "INSUFFICIENT EVIDENCE"
    assert "missing candidate" in result["changes"].values()

    def stop(i, n):
        raise RuntimeError()

    with pytest.raises(RuntimeError):
        db.execute(Config(**opts, limit=5), stop)
    run = db.history()[0]
    assert run["status"] == "interrupted" and run["summary"]["not_evaluated"] == 4
    with pytest.raises(ValueError):
        db.select(run["id"])
    d = db.add_dataset(Dataset(name="subset", cases=seed().cases[:5]))
    k = db.execute(Config(dataset=d, prompt=1))
    assert not db.assessment(a, k, Gates())["changes"]


def test_live_guards(db, monkeypatch):
    opts = {"dataset": db.datasets()[0]["id"], "prompt": 1, "provider": "gemini"}
    with pytest.raises(ValueError):
        Config(**opts)
    with pytest.raises(ValueError):
        Config(**opts, authorize_live=True, limit=11)
    c = Config(**opts, authorize_live=True, limit=2, input_price=1, output_price=2)
    with pytest.raises(ValueError):
        db.execute(c)
    from google import genai

    monkeypatch.setenv("GEMINI_API_KEY", "secret-value")

    class Fake:
        def __init__(self, **kwargs):
            assert kwargs["api_key"] == "secret-value"
            assert kwargs["http_options"].retry_options.attempts == 2
            self.models = self

        def generate_content(self, **kwargs):
            return SimpleNamespace(
                text="Tokyo",
                usage_metadata=SimpleNamespace(
                    total_token_count=12, prompt_token_count=10, candidates_token_count=2
                ),
            )

        def close(self):
            pass

    monkeypatch.setattr(genai, "Client", Fake)
    run = db.run(db.execute(c))
    assert run["summary"]["tokens"] == 24
    assert run["summary"]["cost_usd"] == pytest.approx(0.000028)

    def fail(*args, **kwargs):
        raise TimeoutError("secret-value")

    monkeypatch.setattr(Fake, "generate_content", fail)
    r = db.run(db.execute(c))
    assert r["status"] == "errors" and r["summary"]["not_evaluated"] == 1
    assert "secret-value" not in json.dumps(r)
    assert "timeout" in r["rows"][0]["error"]


def test_judge():
    judge = SimpleNamespace(judge=lambda *args: ("{}", None))
    assert evaluate(seed().cases[0], 0, None, Offline("correct"), judge)["status"] == "error"
    judge.judge = lambda *args: (
        json.dumps(
            {
                "correctness": 3,
                "relevance": 5,
                "clarity": 4,
                "adherence": 4,
                "completeness": 4,
                "explanation": "Incomplete",
            }
        ),
        None,
    )
    r = evaluate(seed().cases[0], 0, None, Offline("correct"), judge)
    assert r["status"] == "failed" and r["judge"]["clarity"] == 4


def test_api(db):
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.post("/runs", json={"api_key": "secret-value"}).status_code == 422
    assert "secret-value" not in client.post("/runs", json={"prompt": "secret-value"}).text
    assert client.get("/runs/999").status_code == 404
    dataset = client.get("/datasets").json()[0]["id"]
    key = client.post("/runs", json={"dataset": dataset, "prompt": 1, "workers": 2}).json()["id"]
    assert client.get(f"/runs/{key}/results/FAC-01").json()["status"] == "passed"
    assert client.post(f"/baseline/{key}").status_code == 200
    assert client.get(f"/reports/{key}/json").json()["summary"]["total"] == 108
    assert client.post("/compare", json={"baseline": key, "candidate": key}).status_code == 200


def test_upload_and_csv_safety(db):
    client = TestClient(app)
    raw = b"id,category,input,expected,method\nX,Test,Repeat exactly,=1+1,exact"
    response = client.post("/import?name=fixture", files={"file": ("cases.csv", raw, "text/csv")})
    assert response.status_code == 201
    dataset = response.json()["id"]
    key = db.execute(Config(dataset=dataset, prompt=1, profile="correct"))
    assert db.run(key)["rows"][0]["response"] == "=1+1"
    assert "'=1+1" in db.report(key, "csv")
    assert db.assessment(key, key, Gates())["status"] == "INSUFFICIENT EVIDENCE"
    assert (
        client.post("/import?name=fixture", files={"file": ("cases.csv", raw)}).status_code == 422
    )


def test_model_error_is_not_a_pass(db, monkeypatch):
    def fail(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(Offline, "generate", fail)
    key = db.execute(Config(dataset=db.datasets()[0]["id"], prompt=1, limit=1))
    run = db.run(key)
    assert run["summary"]["error"] == 1 and run["summary"]["rate"] == 0
    assert "private" not in db.report(key, "json")
