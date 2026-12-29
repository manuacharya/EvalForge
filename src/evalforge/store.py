import csv
import io
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from .analysis import compare, summarize
from .engine import Gemini, Offline, evaluate
from .models import Config, Dataset, Prompt, now

DDL = """
CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,name TEXT NOT NULL,n INTEGER);
CREATE TABLE IF NOT EXISTS cases(dataset TEXT REFERENCES datasets,id TEXT,data TEXT,PRIMARY KEY(dataset,id));
CREATE TABLE IF NOT EXISTS prompts(id INTEGER PRIMARY KEY,name TEXT,version TEXT,created TEXT,data TEXT,UNIQUE(name,version));
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,dataset TEXT REFERENCES datasets,prompt_id INTEGER REFERENCES prompts,
created TEXT,finished TEXT,status TEXT,config TEXT,prompt TEXT,summary TEXT,UNIQUE(id,dataset));
CREATE INDEX IF NOT EXISTS by_dataset ON runs(dataset,id);
CREATE TABLE IF NOT EXISTS results(run INTEGER,dataset TEXT,id TEXT,data TEXT,PRIMARY KEY(run,id),
FOREIGN KEY(run,dataset) REFERENCES runs(id,dataset), FOREIGN KEY(dataset,id) REFERENCES cases(dataset,id));
CREATE TABLE IF NOT EXISTS baseline(slot INTEGER PRIMARY KEY CHECK(slot=1),run INTEGER REFERENCES runs);
CREATE TABLE IF NOT EXISTS comparisons(id INTEGER PRIMARY KEY,a INTEGER REFERENCES runs,b INTEGER REFERENCES runs,created TEXT,data TEXT);
CREATE TABLE IF NOT EXISTS reports(run INTEGER REFERENCES runs,created TEXT,format TEXT,bytes INTEGER);
"""


class Store:
    def __init__(self, path=None):
        self.path = path or os.getenv("EVALFORGE_DB", "evalforge.db")
        with self.db() as db:
            db.executescript(DDL)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("pragma foreign_keys=on")
        try:
            with db:
                yield db
        except sqlite3.IntegrityError:
            raise ValueError("Duplicate record or invalid reference") from None
        finally:
            db.close()

    def query(self, sql, *args):
        with self.db() as db:
            return [dict(r) for r in db.execute(sql, args)]

    def one(self, sql, *args):
        items = self.query(sql, *args)
        if not items:
            raise LookupError("Record not found")
        return items[0]

    def add_dataset(self, d: Dataset):
        key = d.fingerprint
        with self.db() as db:
            db.execute("insert into datasets values(?,?,?)", (key, d.name, len(d.cases)))
            db.executemany(
                "insert into cases values(?,?,?)",
                [(key, c.id, c.model_dump_json()) for c in d.cases],
            )
        return key

    def dataset(self, key):
        name = self.one("select name from datasets where id=?", key)["name"]
        return Dataset(
            name=name,
            cases=[
                json.loads(r["data"])
                for r in self.query(
                    "select data from cases where dataset=? order by rowid limit 200", key
                )
            ],
        )

    def datasets(self):
        return self.query("select * from datasets order by rowid desc limit 100")

    def add_prompt(self, p: Prompt):
        with self.db() as db:
            return db.execute(
                "insert into prompts(name,version,created,data) values(?,?,?,?)",
                (p.name, p.version, now(), p.model_dump_json()),
            ).lastrowid

    def prompts(self):
        return [
            dict(id=r["id"], created=r["created"], **json.loads(r["data"]))
            for r in self.query("select * from prompts order by id desc limit 100")
        ]

    def init(self):
        from .seed import seed

        if not self.datasets():
            self.add_dataset(seed())
        if not self.prompts():
            self.add_prompt(
                Prompt(
                    name="Dispatch",
                    version="1",
                    model="simulator",
                    instruction="Answer precisely and follow the requested format.",
                    description="Offline reference prompt",
                )
            )

    def unpack(self, r):
        for k in ("config", "prompt", "summary"):
            r[k] = json.loads(r[k]) if r[k] else None
        return r

    def history(self, offset=0):
        return [
            self.unpack(r)
            for r in self.query("select * from runs order by id desc limit 100 offset ?", offset)
        ]

    def run(self, key):
        r = self.unpack(self.one("select * from runs where id=?", key))
        r["rows"] = [
            json.loads(x["data"])
            for x in self.query(
                "select data from results where run=? order by rowid limit 200", key
            )
        ]
        r["summary"] = summarize(r["rows"], r["config"])
        return r

    def execute(self, c: Config, progress=None):
        cases = self.dataset(c.dataset).cases[: c.limit]
        p = Prompt.model_validate_json(
            self.one("select data from prompts where id=?", c.prompt)["data"]
        )
        live = Gemini() if c.provider == "gemini" or c.judge else None
        provider = live if c.provider == "gemini" else Offline(c.profile)
        rows = [
            {
                "id": x.id,
                "category": x.category,
                "method": x.method,
                "status": "not_evaluated",
                "checks": {},
            }
            for x in cases
        ]
        with self.db() as db:
            key = db.execute(
                "insert into runs(dataset,prompt_id,created,status,config,prompt) values(?,?,?,'running',?,?)",
                (c.dataset, c.prompt, now(), c.model_dump_json(), p.model_dump_json()),
            ).lastrowid
            db.executemany(
                "insert into results values(?,?,?,?)",
                [(key, c.dataset, r["id"], json.dumps(r)) for r in rows],
            )
        pending = []

        def flush(db):
            db.executemany("update results set data=? where run=? and id=?", pending)
            pending.clear()

        status = "interrupted"
        try:

            def work(i):
                return evaluate(cases[i], i, p, provider, live if c.judge else None)

            with ThreadPoolExecutor(max_workers=c.workers) as pool:
                stream = map(work, range(len(rows))) if live else pool.map(work, range(len(rows)))
                for i, result in enumerate(stream):
                    pending.append((json.dumps(result), key, result["id"]))
                    if live or len(pending) >= 32:
                        with self.db() as db:
                            flush(db)
                    rows[i] = result
                    if progress:
                        progress(i + 1, len(rows))
                    if live and result["status"] == "error":
                        break
            status = "errors" if any(r["status"] == "error" for r in rows) else "complete"
        finally:
            with self.db() as db:
                flush(db)
                db.execute(
                    "update runs set summary=?,status=?,finished=? where id=?",
                    (json.dumps(summarize(rows, c.model_dump())), status, now(), key),
                )
            if live:
                live.client.close()
        return key

    def baseline(self):
        rows = self.query("select run from baseline")
        return rows[0]["run"] if rows else None

    def select(self, key):
        if self.run(key)["status"] != "complete":
            raise ValueError("Choose a complete baseline")
        with self.db() as db:
            db.execute("insert or replace into baseline values(1,?)", (key,))

    def assessment(self, a, b, gates, save=True):
        result = compare(self.run(a), self.run(b), gates)
        if save:
            with self.db() as db:
                db.execute(
                    "insert into comparisons(a,b,created,data) values(?,?,?,?)",
                    (a, b, now(), json.dumps(result)),
                )
        return result

    def report(self, key, fmt):
        r = self.run(key)
        label = "SIMULATED" if r["config"]["provider"] == "offline" else "LIVE"
        r["source"] = label
        r["cases"] = [c.model_dump() for c in self.dataset(r["dataset"]).cases[: len(r["rows"])]]
        if fmt == "json":
            data = json.dumps(r, indent=2, ensure_ascii=False)
        elif fmt == "csv":
            out = io.StringIO()
            writer = csv.writer(out)
            fields = [
                "id",
                "category",
                "status",
                "response",
                "ms",
                "checks",
                "error",
                "usage",
                "judge",
                "judge_usage",
            ]
            writer.writerow(["run", "source", *fields])

            def safe(v):
                if isinstance(v, dict):
                    return json.dumps(v)
                return (
                    "'" + v
                    if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                    else v
                )

            for row in r["rows"]:
                writer.writerow([key, label, *[safe(row.get(f)) for f in fields]])
            data = out.getvalue()
        elif fmt == "txt":
            s = r["summary"]
            data = f"EvalForge  /  Run {key}  /  {label}  /  {r['status']}\n{r['created']}   {r['prompt']['model']}   {r['prompt']['name']} v{r['prompt']['version']}\n{s['passed']} of {s['total']} passed ({s['rate']:.1%})   {s['failed']} failed   {s['error']} errors   {s['not_evaluated']} pending\n"
            data += "\n".join(f"{k}   {v:.1%}" for k, v in s["categories"].items())
            data += "\n\nReview\n" + "\n".join(
                x["id"]
                + "  "
                + x["status"]
                + "  "
                + x.get("error", ", ".join(k for k, v in x["checks"].items() if not v["passed"]))
                for x in r["rows"]
                if x["status"] != "passed"
            )
        else:
            raise ValueError("Unknown report format")
        with self.db() as db:
            db.execute("insert into reports values(?,?,?,?)", (key, now(), fmt, len(data.encode())))
        return data
