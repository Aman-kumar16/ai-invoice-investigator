"""Resolve user-facing sample metadata to a private object key."""

import os
from pathlib import Path

from pydantic import BaseModel, TypeAdapter


class SampleInfo(BaseModel):
    id: str
    name: str
    description: str
    file_name: str


class Sample(SampleInfo):
    file_path: str


def samples() -> list[Sample]:
    path = Path(os.getenv("INVOICE_CATALOGUE", "sample_catalogue.json"))
    return TypeAdapter(list[Sample]).validate_json(path.read_bytes())


def find_sample(sample_id: str) -> Sample | None:
    return next((sample for sample in samples() if sample.id == sample_id), None)
