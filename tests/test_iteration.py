"""
tests/test_iteration.py — Unit tests for the CoT iteration engine.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from moon_cot.core.schema_discovery import FieldDef
from moon_cot.core.iteration import run_iterations, _parse_response


class MockAdapter:
    backend_name = "mock"
    model_name = "mock"

    def __init__(self, responses):
        self._responses = iter(responses if isinstance(responses, list) else [responses])

    def generate(self, prompt: str) -> str:
        try:
            return next(self._responses)
        except StopIteration:
            return "{}"


SCHEMA = [
    FieldDef(name="doc.cpf",  description="CPF",  required=True,
             regex_hint=r"\b(\d{3}\.\d{3}\.\d{3}-\d{2})\b"),
    FieldDef(name="doc.name", description="Name", required=True),
    FieldDef(name="doc.date", description="Date", required=False, field_type="date"),
]

TEXT_WITH_CPF = "Empreendedor: João Silva, CPF 123.456.789-00, Data 01/01/2024"


# ---------------------------------------------------------------------------
# _parse_response
# ---------------------------------------------------------------------------

def test_parse_plain_json():
    text = '{"doc.cpf": "123.456.789-00"}'
    result = _parse_response(text)
    assert result == {"doc.cpf": "123.456.789-00"}


def test_parse_json_in_markdown():
    text = "```json\n{\"doc.cpf\": \"123\"}\n```"
    result = _parse_response(text)
    assert result == {"doc.cpf": "123"}


def test_parse_returns_none_on_garbage():
    result = _parse_response("not json at all")
    assert result is None


# ---------------------------------------------------------------------------
# Regex pre-fill (iter 0)
# ---------------------------------------------------------------------------

def test_iter0_regex_prefill():
    adapter = MockAdapter('{"doc.name": "João Silva", "doc.date": "01/01/2024"}')
    result = run_iterations(TEXT_WITH_CPF, SCHEMA, adapter, max_iter=1)
    campos = result.running_json["campos"]
    # CPF should be found by regex in iter 0
    assert campos.get("doc.cpf", {}).get("value") == "123.456.789-00"
    assert campos.get("doc.cpf", {}).get("source") == "regex"


# ---------------------------------------------------------------------------
# LLM fills remaining fields
# ---------------------------------------------------------------------------

def test_llm_fills_name():
    llm_resp = '{"doc.cpf": "123.456.789-00", "doc.name": "João Silva", "doc.date": null}'
    adapter = MockAdapter([llm_resp])
    result = run_iterations(TEXT_WITH_CPF, SCHEMA, adapter, max_iter=1)
    campos = result.running_json["campos"]
    assert campos.get("doc.name", {}).get("value") == "João Silva"
    assert campos.get("doc.name", {}).get("source") == "llm"


# ---------------------------------------------------------------------------
# Guardrail (a): stop on no progress
# ---------------------------------------------------------------------------

def test_stops_on_no_progress():
    # First call fills cpf+name, second call returns same values (no progress)
    r1 = '{"doc.name": "Alice", "doc.date": null}'
    r2 = '{"doc.name": "Alice", "doc.date": null}'  # same — no progress
    adapter = MockAdapter([r1, r2])
    result = run_iterations("some text", SCHEMA, adapter, max_iter=5)
    assert result.stopped_early
    assert result.stop_reason == "no_progress"
    # Should have stopped after iter 2, not run all 5
    assert result.total_llm_calls <= 3


# ---------------------------------------------------------------------------
# Guardrail (c): consecutive JSON errors
# ---------------------------------------------------------------------------

def test_stops_on_consecutive_json_errors():
    adapter = MockAdapter(["not json"] * 5)
    result = run_iterations("some text", SCHEMA, adapter, max_iter=10)
    assert result.stopped_early
    assert result.stop_reason == "consecutive_json_parse_failures"
    assert result.total_llm_calls == 3


# ---------------------------------------------------------------------------
# All fields filled → early stop
# ---------------------------------------------------------------------------

def test_early_stop_when_all_fields_filled():
    llm_resp = '{"doc.cpf": "123.456.789-00", "doc.name": "Maria", "doc.date": "02/02/2024"}'
    adapter = MockAdapter([llm_resp])
    result = run_iterations(TEXT_WITH_CPF, SCHEMA, adapter, max_iter=5)
    # All 3 fields filled → pipeline should stop after iter 1
    assert result.filled_count == 3
    assert result.total_llm_calls == 1
