"""
tests/test_schema_discovery.py — Unit tests for schema discovery module.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from moon_cot.core.schema_discovery import (
    FieldDef,
    _extract_json_array,
    _parse_field_defs,
    discover_schema,
)


class MockAdapter:
    backend_name = "mock"
    model_name = "mock-model"

    def __init__(self, response: str):
        self._response = response

    def generate(self, prompt: str) -> str:
        return self._response


# ---------------------------------------------------------------------------
# _extract_json_array
# ---------------------------------------------------------------------------

def test_extract_plain_array():
    text = '[{"name": "foo", "description": "bar"}]'
    result = _extract_json_array(text)
    assert result == [{"name": "foo", "description": "bar"}]


def test_extract_array_in_markdown():
    text = "```json\n[{\"name\": \"x\"}]\n```"
    result = _extract_json_array(text)
    assert result == [{"name": "x"}]


def test_extract_empty_fallback():
    assert _extract_json_array("no json here") == []


# ---------------------------------------------------------------------------
# _parse_field_defs
# ---------------------------------------------------------------------------

def test_parse_field_defs_basic():
    raw = [{"name": "doc.cpf", "description": "CPF", "field_type": "str"}]
    fields = _parse_field_defs(raw)
    assert len(fields) == 1
    assert fields[0].name == "doc.cpf"
    assert fields[0].field_type == "str"


def test_parse_field_defs_skips_empty_name():
    raw = [{"name": "", "description": "nothing"}, {"name": "valid.field"}]
    fields = _parse_field_defs(raw)
    assert len(fields) == 1
    assert fields[0].name == "valid.field"


# ---------------------------------------------------------------------------
# discover_schema: seed mode
# ---------------------------------------------------------------------------

def test_discover_schema_seed_mode_no_llm():
    seed = [FieldDef(name="a.field", description="test")]
    adapter = MockAdapter("")
    result = discover_schema("text", adapter, seed_schema=seed, mode="seed")
    assert len(result) == 1
    assert result[0].name == "a.field"


def test_discover_schema_seed_mode_empty_seed_returns_empty():
    adapter = MockAdapter("")
    result = discover_schema("text", adapter, seed_schema=None, mode="seed")
    assert result == []


# ---------------------------------------------------------------------------
# discover_schema: auto mode
# ---------------------------------------------------------------------------

def test_discover_schema_auto_mode_parses_response():
    llm_response = '[{"name": "doc.nome", "description": "Name", "field_type": "str", "example": "X", "regex_hint": null, "required": true, "context_hint": "top of form"}]'
    adapter = MockAdapter(llm_response)
    result = discover_schema("some document text", adapter, mode="auto")
    assert len(result) == 1
    assert result[0].name == "doc.nome"
    assert result[0].required is True


# ---------------------------------------------------------------------------
# discover_schema: hybrid mode
# ---------------------------------------------------------------------------

def test_discover_schema_hybrid_merges_new_fields():
    seed = [FieldDef(name="existing.field")]
    llm_new = '[{"name": "new.field", "description": "New", "field_type": "str", "example": "", "regex_hint": null, "required": false, "context_hint": ""}]'
    adapter = MockAdapter(llm_new)
    result = discover_schema("doc text", adapter, seed_schema=seed, mode="hybrid")
    names = [f.name for f in result]
    assert "existing.field" in names
    assert "new.field" in names


def test_discover_schema_hybrid_no_duplicates():
    seed = [FieldDef(name="dup.field")]
    # LLM returns same field name — should not duplicate
    llm_response = '[{"name": "dup.field", "description": "Dup", "field_type": "str", "example": "", "regex_hint": null, "required": false, "context_hint": ""}]'
    adapter = MockAdapter(llm_response)
    result = discover_schema("doc", adapter, seed_schema=seed, mode="hybrid")
    dup_count = sum(1 for f in result if f.name == "dup.field")
    assert dup_count == 1
