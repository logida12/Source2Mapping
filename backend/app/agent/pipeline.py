"""Agent pipeline: profile -> match -> choose rules -> score -> spec.

The steps are stubs to fill in; `demo_spec()` returns the reference spec so the
API and UI work end to end today.
"""
import json
from pathlib import Path

from app.models.spec import Spec

SAMPLE = Path(__file__).resolve().parents[3] / "samples" / "crm_customer" / "spec.json"


def demo_spec() -> Spec:
    return Spec.model_validate(json.loads(SAMPLE.read_text()))


def run(inputs: dict) -> Spec:
    # TODO: parse target_schema / source_schema DDL, load source_sample or query
    # source_connection, profile, match each target column, build Spec.
    return demo_spec()
