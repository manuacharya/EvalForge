import csv
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .models import Config, Dataset, Gates, Model, Name, Prompt, read_dataset
from .responses import Comparison, DatasetInfo, PromptInfo, Result, Run, RunInfo
from .store import Store

app = FastAPI(title="EvalForge", version="1.0.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
DB = Annotated[Store, Depends(lambda: Store())]


@app.middleware("http")
async def restrict(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit() or len(size) > 9 or int(size) > 1100000:
            return JSONResponse({"detail": "Body size required, maximum 1.1 MB"}, 413)
        if request.headers.get("origin") not in (None, str(request.base_url).rstrip("/")):
            return JSONResponse({"detail": "Local requests only"}, 403)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {
            "detail": [
                {"field": ".".join(map(str, e["loc"])), "message": e["msg"]}
                for e in exc.errors()[:10]
            ]
        },
        422,
    )


@app.exception_handler(ValueError)
@app.exception_handler(csv.Error)
async def bad(request, exc):
    return JSONResponse(
        {"detail": str(exc) if type(exc) == ValueError else "Invalid file format"}, 422
    )


@app.exception_handler(LookupError)
async def missing(request, exc):
    return JSONResponse({"detail": "Record not found"}, 404)


@app.get("/health")
def health(db: DB) -> dict:
    return {"status": "ok", "version": "1.0.0", "baseline": db.baseline()}


@app.get("/datasets", response_model=list[DatasetInfo])
def datasets(db: DB) -> list[dict]:
    return db.datasets()


@app.get("/datasets/{key}")
def dataset(key: str, db: DB) -> Dataset:
    return db.dataset(key)


@app.post("/datasets", status_code=201)
def create(d: Dataset, db: DB) -> dict[str, str]:
    return {"id": db.add_dataset(d)}


@app.post("/import", status_code=201)
def upload(name: Name, file: UploadFile, db: DB) -> dict[str, str]:
    return create(
        read_dataset(name, file.file.read(1000001), (file.filename or "").split(".")[-1].lower()),
        db,
    )


@app.get("/prompts", response_model=list[PromptInfo])
def prompts(db: DB) -> list[dict]:
    return db.prompts()


@app.post("/prompts", status_code=201)
def prompt(p: Prompt, db: DB) -> dict[str, int]:
    return {"id": db.add_prompt(p)}


@app.get("/runs", response_model=list[RunInfo])
def history(db: DB, offset: int = Query(0, ge=0, le=1000000)) -> list[dict]:
    return db.history(offset)


@app.post("/runs", status_code=201)
def execute(config: Config, db: DB) -> dict[str, int]:
    return {"id": db.execute(config)}


@app.get("/runs/{key}", response_model=Run)
def run(key: int, db: DB) -> dict:
    return db.run(key)


@app.get("/runs/{key}/results/{case_id:path}", response_model=Result)
def result(key: int, case_id: str, db: DB) -> dict:
    for row in db.run(key)["rows"]:
        if row["id"] == case_id:
            return row
    raise LookupError()


@app.post("/baseline/{key}")
def baseline(key: int, db: DB) -> dict[str, int]:
    db.select(key)
    return {"baseline": key}


class Pair(Model):
    baseline: int
    candidate: int
    gates: Gates = Gates()


@app.post("/compare", response_model=Comparison)
@app.post("/gates", response_model=Comparison)
def comparison(pair: Pair, db: DB) -> dict:
    return db.assessment(pair.baseline, pair.candidate, pair.gates)


@app.get("/reports/{key}/{fmt}")
def report(key: int, fmt: Literal["csv", "json", "txt"], db: DB) -> Response:
    return Response(
        db.report(key, fmt),
        media_type={"csv": "text/csv", "json": "application/json", "txt": "text/plain"}[fmt],
        headers={"Content-Disposition": f'attachment; filename="run-{key}.{fmt}"'},
    )
