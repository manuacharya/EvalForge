import csv
import hashlib
import io
import json
import math
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


def now():
    return datetime.now(UTC).isoformat()


Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[\w .:/+@-]+$"
    ),
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
Rate = Annotated[float, Field(ge=0, le=1)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Case(Model):
    id: Name
    category: Name
    input: Text
    expected: Text
    method: Literal[
        "exact", "normalized", "classification", "numeric", "json", "overlap", "content"
    ]
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    tags: list[Name] = Field(default_factory=list, max_length=20)
    required: list[Text] = Field(default_factory=list, max_length=20)
    prohibited: list[Text] = Field(default_factory=list, max_length=20)
    expected_schema: dict | None = None
    tolerance: float = Field(default=0, ge=0)
    threshold: Rate = 0.7

    @model_validator(mode="after")
    def criteria(self):
        if self.method == "numeric" and not math.isfinite(float(self.expected)):
            raise ValueError("Finite reference required")
        if self.method == "content" and not self.required:
            raise ValueError("Supply required terms")
        if self.method == "json":
            from jsonschema import Draft202012Validator, SchemaError, ValidationError

            s = self.expected_schema
            if (
                not s
                or set(s) - {"type", "properties", "required", "additionalProperties"}
                or s.get("type") != "object"
                or not isinstance(s.get("properties"), dict)
                or not s.get("required")
                or not isinstance(s.get("additionalProperties", False), bool)
            ):
                raise ValueError("Supply a flat object schema with required fields")
            for value in s["properties"].values():
                if (
                    not isinstance(value, dict)
                    or set(value) != {"type"}
                    or value["type"] not in ("string", "integer", "boolean", "number")
                ):
                    raise ValueError("Use primitive field types")
            try:
                Draft202012Validator.check_schema(s)
                if not set(s["required"]) <= s["properties"].keys():
                    raise ValueError()
                Draft202012Validator(s).validate(parse_json(self.expected))
            except (SchemaError, ValidationError, ValueError, RecursionError):
                raise ValueError("Invalid schema or JSON reference") from None
        elif self.expected_schema is not None:
            raise ValueError("Schema requires JSON method")
        return self


def parse_json(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return dict(pairs)

    def reject(value):
        raise ValueError("Invalid number")

    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
    except RecursionError:
        raise ValueError("Excessive nesting") from None


class Dataset(Model):
    name: Name
    cases: list[Case] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique(self):
        for attr in ("id", "input"):
            if len({" ".join(getattr(c, attr).casefold().split()) for c in self.cases}) != len(
                self.cases
            ):
                raise ValueError(f"Duplicate case {attr}")
        if len(self.model_dump_json().encode()) > 1_000_000:
            raise ValueError("Expanded dataset exceeds 1 MB")
        return self

    @property
    def fingerprint(self):
        # Serialize implicit and explicit zero tolerances identically across CSV, JSON and SQLite.
        rows = [c.model_dump() for c in self.cases]
        for row in rows:
            if row["tolerance"] == 0:
                row["tolerance"] = 0
        raw = json.dumps(rows, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()


def read_dataset(name, data, fmt):
    if len(data) > 1_000_000:
        raise ValueError("File exceeds 1 MB")
    raw = data.decode("utf-8-sig")
    if fmt == "json":
        rows = parse_json(raw)
    elif fmt == "csv":
        reader = csv.DictReader(io.StringIO(raw), strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Check CSV headings")
        rows = []
        for row in reader:
            if None in row or len(rows) >= 200:
                raise ValueError("Check column count and 200 case limit")
            rows.append(
                {
                    k: parse_json(v)
                    if k in ("tags", "required", "prohibited", "expected_schema")
                    else v
                    for k, v in row.items()
                    if v
                }
            )
    else:
        raise ValueError("Use JSON or CSV")
    return Dataset(name=name, cases=rows)


class Prompt(Model):
    name: Name
    version: Name
    instruction: Text
    model: Name
    temperature: float = Field(default=0, ge=0, le=2)
    description: str = Field(default="", max_length=500)


class Config(Model):
    dataset: Name
    prompt: int = Field(gt=0)
    provider: Literal["offline", "gemini"] = "offline"
    profile: Literal[
        "baseline",
        "improved",
        "regressed",
        "correct",
        "incorrect",
        "malformed",
        "missing",
        "instruction",
    ] = "baseline"
    judge: bool = False
    authorize_live: bool = False
    limit: int | None = Field(default=None, ge=1, le=200)
    workers: int = Field(default=1, ge=1, le=3)
    input_price: float | None = Field(default=None, ge=0, le=100000)
    output_price: float | None = Field(default=None, ge=0, le=100000)

    @model_validator(mode="after")
    def bounds(self):
        if (self.provider == "gemini" or self.judge) and (
            not self.authorize_live or not self.limit or self.limit > 10 or self.workers != 1
        ):
            raise ValueError("Authorize live use, select 1–10 cases and one worker")
        return self


class Gates(Model):
    minimum: Rate = 0.85
    decline: Rate = 0.05
    compliance: Rate = 0.9
    errors: Rate = 0
    critical: dict[Name, Rate] = Field(default_factory=dict)
    latency_ms: float | None = Field(default=None, gt=0)
