# -*- coding: utf-8 -*-
"""pytest configuration for the riko test suite.

This module MUST apply the Windows-compat import shim *before* any test module
imports riko. ``riko.utils`` imports the Unix-only ``fcntl`` module and the
Unix-only ``os.O_NONBLOCK`` at import time (both are referenced only inside
``make_blocking``, which only runs when nose is loaded). On native Windows those
imports raise ``ModuleNotFoundError`` / ``ImportError``, which would otherwise
make ``import riko.collections`` (and everything downstream) fail.

The shim below lets riko import on Windows *without modifying any shipped riko
code*. It is a no-op on platforms that already provide ``fcntl``/``O_NONBLOCK``.
pytest imports the directory ``conftest.py`` before collecting the test modules
beside it, so the shim is guaranteed to be in place first.
"""
import os
import sys
import types

# --- Windows import shim (idempotent; touches no shipped riko code) ---------
if not hasattr(os, "O_NONBLOCK"):
    os.O_NONBLOCK = 0

if "fcntl" not in sys.modules:
    _fcntl = types.ModuleType("fcntl")
    # Only the names referenced by riko.utils.make_blocking; never exercised
    # under pytest because make_blocking guards on "nose" in sys.modules.
    _fcntl.fcntl = lambda *args, **kwargs: 0
    _fcntl.F_GETFL = 0
    _fcntl.F_SETFL = 0
    sys.modules["fcntl"] = _fcntl
# ---------------------------------------------------------------------------

# The existing tests/test_examples.py (nose) and tests/test.py (scripttest)
# target Python-2-era tooling that is not installed and is incompatible with
# this interpreter. They are intentionally left untouched; we just keep pytest
# from trying (and failing) to collect them here. tests/test.py does not match
# pytest's default ``test_*.py`` pattern, but it is listed for clarity.
collect_ignore = ["test_examples.py", "test.py"]
