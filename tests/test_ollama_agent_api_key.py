"""Tests for ollama_agent.py's OLLAMA_API_KEY handling at import time.

The Authorization header is built at module level, so the only way to
exercise that branch is to re-import the module with the variable set.
importlib.reload re-runs the module top level; the MCP monkey-patch it
applies is a plain attribute assignment, so reloading is idempotent, and
each test restores the module to its no-key state afterwards.
"""
import importlib

import ollama_agent


def test_api_key_sets_bearer_authorization_header(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key-123")
    try:
        importlib.reload(ollama_agent)
        assert ollama_agent.ollama_headers == {
            "Authorization": "Bearer test-key-123"
        }
    finally:
        monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
        importlib.reload(ollama_agent)
    assert ollama_agent.ollama_headers == {}


def test_no_api_key_leaves_headers_empty(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    importlib.reload(ollama_agent)
    assert ollama_agent.ollama_headers == {}
