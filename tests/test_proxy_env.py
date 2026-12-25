"""Tests for proxy_env.normalize_no_proxy_env and its effect on imports.

httpx (used by the `ollama` client, which builds an httpx.Client at import
time) raises `httpx.InvalidURL: Invalid port: ':1]'` when `no_proxy` holds
bracketed IPv6 literals such as `[::1]`. The unit tests pin the rewrite
rules; the subprocess test proves the real modules import with a bracketed
`no_proxy` set -- the failure this fix exists for.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

import proxy_env


def test_bracketed_ipv6_entries_are_unbracketed(monkeypatch):
    monkeypatch.setenv(
        "no_proxy", "localhost,127.0.0.1,::1,[::1],198.19.0.1,[fd8b:4f84:7d32:99::1]"
    )
    assert proxy_env.normalize_no_proxy_env() is True
    assert os.environ["no_proxy"] == (
        "localhost,127.0.0.1,::1,::1,198.19.0.1,fd8b:4f84:7d32:99::1"
    )


def test_bracketed_ipv6_with_port_is_unbracketed(monkeypatch):
    # "[::1]:8080" crashes httpx the same way ("Invalid port: ':1]:8080'");
    # the port suffix survives the unbracketing.
    monkeypatch.setenv("no_proxy", "[::1]:8080,localhost,[fd8b::1]:3128")
    assert proxy_env.normalize_no_proxy_env() is True
    assert os.environ["no_proxy"] == "::1:8080,localhost,fd8b::1:3128"
    assert proxy_env.normalize_no_proxy_env() is False


def test_uppercase_var_is_normalized_too(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "[::1],localhost")
    assert proxy_env.normalize_no_proxy_env() is True
    assert os.environ["NO_PROXY"] == "::1,localhost"


def test_plain_entries_are_left_untouched(monkeypatch):
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1,::1,example.com")
    assert proxy_env.normalize_no_proxy_env() is False
    assert os.environ["no_proxy"] == "localhost,127.0.0.1,::1,example.com"


def test_non_ipv6_brackets_are_left_untouched(monkeypatch):
    monkeypatch.setenv("no_proxy", "[example.com],localhost")
    assert proxy_env.normalize_no_proxy_env() is False
    assert os.environ["no_proxy"] == "[example.com],localhost"


def test_missing_vars_are_a_no_op(monkeypatch):
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    assert proxy_env.normalize_no_proxy_env() is False


def test_normalization_is_idempotent(monkeypatch):
    monkeypatch.setenv("no_proxy", "[::1],[fd8b:4f84:7d32:99::1]")
    assert proxy_env.normalize_no_proxy_env() is True
    assert proxy_env.normalize_no_proxy_env() is False
    assert os.environ["no_proxy"] == "::1,fd8b:4f84:7d32:99::1"


def _runtime_deps_installed():
    """True only when the real runtime packages are installed.

    find_spec (not an import) so this stays safe to call before any
    proxy normalization: importing ollama itself builds an httpx client
    and would raise on a bracketed no_proxy.
    """
    return all(
        importlib.util.find_spec(name) is not None
        for name in ("anyio", "ollama", "mcp")
    )


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(
    not _runtime_deps_installed(),
    reason="runtime deps (anyio/ollama/mcp) not installed; see requirements.txt",
)
def test_modules_import_with_bracketed_ipv6_no_proxy():
    """Regression test: importing both agent modules must succeed when
    no_proxy carries bracketed IPv6 literals (the spelling this VM's
    environment ships). Before proxy_env.py, the child died at
    `import ollama` with `httpx.InvalidURL: Invalid port: ':1]'`."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "http_proxy": "http://hatch-egress-proxy:3128",
        "https_proxy": "http://hatch-egress-proxy:3128",
        "no_proxy": "localhost,127.0.0.1,::1,[::1],[fd8b:4f84:7d32:99::1]",
        "NO_PROXY": "localhost,127.0.0.1,::1,[::1],[fd8b:4f84:7d32:99::1]",
    }
    proc = subprocess.run(
        [sys.executable, "-c", "import ollama_agent; import curious_robot.agent"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
