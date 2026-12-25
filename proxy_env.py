"""Normalize proxy env vars before any httpx-based client is imported.

httpx (used by the `ollama` client, which builds an httpx.Client at import
time) misparses bracketed IPv6 literals in `no_proxy`/`NO_PROXY` -- e.g.
`[::1]` -- and raises `httpx.InvalidURL: Invalid port: ':1]'` while
constructing the client. httpx handles the bare form (`::1`) correctly, so
this rewrites bracketed IPv6 entries to their bare equivalent in place.
Entries that are not bracketed IPv6 literals are left untouched, and the
function is idempotent, so calling it on every import is safe.

This matters in practice because sandboxed/VM environments commonly ship a
`no_proxy` that lists the IPv6 loopback bracketed (`[::1]`); without this,
merely importing `ollama_agent` or `curious_robot.agent` crashes there.
"""

import os
import re

# A bracketed IPv6 literal: "[...]" where the inside is only hex digits and
# colons and contains at least one colon (so "[::1]" and
# "[fd8b:4f84:7d32:99::1]" match, but "[example.com]" does not). An
# optional ":port" suffix is kept: "[::1]:8080" crashes httpx the same
# way ("Invalid port: ':1]:8080'") and unbrackets to "::1:8080", which
# httpx accepts.
_BRACKETED_IPV6 = re.compile(r"^\[([0-9a-fA-F:]*:[0-9a-fA-F:]*)\](:\d+)?$")

_NO_PROXY_VARS = ("no_proxy", "NO_PROXY")


def normalize_no_proxy_env():
    """Unbracket IPv6 literals in no_proxy/NO_PROXY, in place.

    Returns True if any entry was rewritten, False otherwise.
    """
    changed = False
    for var in _NO_PROXY_VARS:
        value = os.environ.get(var)
        if not value:
            continue
        parts = []
        var_changed = False
        for entry in value.split(","):
            entry = entry.strip()
            match = _BRACKETED_IPV6.match(entry)
            if match:
                entry = match.group(1) + (match.group(2) or "")
                var_changed = True
            parts.append(entry)
        if var_changed:
            os.environ[var] = ",".join(parts)
            changed = True
    return changed
