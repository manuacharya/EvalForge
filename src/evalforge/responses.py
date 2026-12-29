"""Public API response contracts."""

from typing import Literal

from .models import Config, Gates, Model, Prompt, Rate


class DatasetInfo(Model):
    id: str
    name: str
    n: int


class PromptInfo(Prompt):
    id: int
    created: str


class Summary(Model):
    total: int
    passed: int
    failed: int
    error: int
    not_evaluated: int
    rate: Rate
    categories: dict[str, Rate]
    compliance: Rate | None
    mean_ms: float | None
    median_ms: float | None
    p95_ms: float | None
    tokens: int | None
    cost_usd: float | None


class Result(Model):
    id: str
    category: str
    method: str
    status: Literal["passed", "failed", "error", "not_evaluated"]
    response: str | None = None
    error: str | None = None
    checks: dict[str, dict]
    usage: dict | None = None
    judge: dict | None = None
    judge_usage: dict | None = None
    ms: float | None = None
    generation_ms: float | None = None


class RunInfo(Model):
    id: int
    dataset: str
    prompt_id: int
    created: str
    finished: str | None
    status: Literal["complete", "running", "interrupted", "errors"]
    config: Config
    prompt: Prompt
    summary: Summary | None


class Run(RunInfo):
    rows: list[Result]


class Comparison(Model):
    baseline: int
    candidate: int
    before: Summary
    after: Summary
    changes: dict[str, str]
    decisions: list[dict]
    status: Literal["PASS", "FAIL", "INSUFFICIENT EVIDENCE"]
    gates: Gates
    limitation: str
