"""Tests for the curious_robot.main() simulation loop.

The entry point's missing-API-key guard is already covered by the
subprocess test in test_curious_robot_main.py (skipped where the runtime
deps are not installed). These tests drive main() itself in-process with
mocked collaborators, covering the 10-step loop, the user-abort path and
the per-step error path -- the parts the subprocess test cannot reach.
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import curious_robot.main as main_module


def _patched_main(monkeypatch):
    """Replace main()'s collaborators with mocks.

    Returns (env, memory, agent) so tests can assert on the calls made.
    """
    env = MagicMock(name="Environment")
    memory = MagicMock(name="MemoryManager")
    memory.get_summary.return_value = "memory summary"
    agent = MagicMock(name="CuriousExplorerAgent")
    agent.step = AsyncMock()
    monkeypatch.setattr(main_module, "Environment", lambda: env)
    monkeypatch.setattr(main_module, "MemoryManager", lambda: memory)
    monkeypatch.setattr(main_module, "CuriousExplorerAgent", lambda e, m: agent)
    return env, memory, agent


def test_main_runs_ten_steps_and_clears_memory(monkeypatch, capsys):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    _env, memory, agent = _patched_main(monkeypatch)

    asyncio.run(main_module.main())

    assert agent.step.await_count == 10
    memory.clear.assert_called_once_with()
    out = capsys.readouterr().out
    assert "SIMULATION SEQUENCE FINISHED" in out
    assert "memory summary" in out


def test_main_exits_1_without_api_key(monkeypatch, capsys):
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    _patched_main(monkeypatch)

    with pytest.raises(SystemExit) as excinfo:
        asyncio.run(main_module.main())

    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    assert "OLLAMA_API_KEY" in out
    assert "not set" in out


def test_main_aborts_cleanly_on_keyboard_interrupt(monkeypatch, capsys):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    _env, _memory, agent = _patched_main(monkeypatch)
    agent.step.side_effect = [None, None, KeyboardInterrupt()]

    asyncio.run(main_module.main())

    assert agent.step.await_count == 3
    out = capsys.readouterr().out
    assert "aborted by user" in out
    # The finished banner still prints after an abort.
    assert "SIMULATION SEQUENCE FINISHED" in out


def test_main_stops_on_step_error(monkeypatch, capsys):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    _env, _memory, agent = _patched_main(monkeypatch)
    agent.step.side_effect = [None, RuntimeError("boom")]

    asyncio.run(main_module.main())

    assert agent.step.await_count == 2
    out = capsys.readouterr().out
    assert "Error during step: boom" in out
    assert "SIMULATION SEQUENCE FINISHED" in out
