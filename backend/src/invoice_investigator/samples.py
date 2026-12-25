"""Shared location and allowlist for synthetic development cases."""

import os
from pathlib import Path

SAMPLES = {"DEV-PRICE-A", "DEV-PRICE-B", "DEV-CHAIN-01"}


def sample_directory() -> Path:
    return Path(
        os.getenv(
            "SAMPLE_DIR", Path(__file__).resolve().parents[3] / "evals/datasets/development/inputs"
        )
    )
