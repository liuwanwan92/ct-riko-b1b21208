# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.conftest
~~~~~~~~~~~~~~
Shared fixtures, constants, and helpers for the riko regression test suite.

Must be loaded before any riko imports to handle Windows incompatibilities
(fcntl / O_NONBLOCK).
"""
import os
import sys
import types
import time
import importlib
import unittest

# ---------------------------------------------------------------------------
# Windows compatibility: mock fcntl and O_NONBLOCK *before* riko is imported
# ---------------------------------------------------------------------------
if sys.platform == "win32":
    _fcntl = types.ModuleType("fcntl")
    _fcntl.fcntl = lambda *a, **kw: 0
    _fcntl.F_GETFL = 3
    _fcntl.F_SETFL = 4
    sys.modules["fcntl"] = _fcntl

    if not hasattr(os, "O_NONBLOCK"):
        os.O_NONBLOCK = 2048

# ---------------------------------------------------------------------------
# Tell pytest to skip legacy test files that require nose / scripttest
# ---------------------------------------------------------------------------
collect_ignore = ["test_examples.py", "test.py"]

# ---------------------------------------------------------------------------
# Now safe to import riko
# ---------------------------------------------------------------------------
from riko import get_path  # noqa: E402
from riko.bado import _issync, _isasync  # noqa: E402

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
FEED_ITEM_KEYS = {
    "author",
    "author.name",
    "author.uri",
    "dc:creator",
    "id",
    "link",
    "pubDate",
    "summary",
    "title",
    "y:id",
    "y:published",
    "y:title",
}

# Commonly-used local data URLs
FEED_XML = get_path("feed.xml")
GAWKER_XML = get_path("gawker.xml")
HEALTH_XML = get_path("health.xml")
GIGS_JSON = get_path("gigs.json")
CNN_HTML = get_path("cnn.html")
BBC_HTML = get_path("bbc.html")
PLACES_XML = get_path("places.xml")
SCHOOLS_XML = get_path("schools.xml")
COUNTRIES_CSV = get_path("countries.csv")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def local_url(filename):
    """Return a file:// URL for a bundled riko data file."""
    return get_path(filename)


def normalize_items(items, sort_key="title"):
    """Sort a list of dicts by *sort_key* for order-agnostic comparison."""
    return sorted(items, key=lambda x: str(x.get(sort_key, "")))


def items_equivalent(a, b, sort_key="title"):
    """Return True when two item lists are identical after normalisation."""
    return normalize_items(a, sort_key) == normalize_items(b, sort_key)


def run_async(coro_func):
    """Run an async coroutine using FakeReactor.

    Returns whatever the coroutine yields/returns.  Falls back to returning
    ``None`` when Twisted is not installed.
    """
    if _issync:
        return None

    from riko.bado import coroutine, react
    from riko.bado.mock import FakeReactor

    result = {}

    @coroutine
    def _runner(reactor):
        result["value"] = yield coro_func()

    try:
        react(_runner, _reactor=FakeReactor())
    except SystemExit:
        pass
    return result.get("value")


def twisted_available():
    """Return True when Twisted is installed and async pipes work."""
    return _isasync


# ---------------------------------------------------------------------------
# Skip decorators (pytest-compatible; harmless under nose)
# ---------------------------------------------------------------------------
try:
    import pytest

    requires_twisted = pytest.mark.skipif(
        not twisted_available(), reason="Twisted not installed"
    )
    requires_lxml = pytest.mark.skipif(
        importlib.util.find_spec("lxml") is None, reason="lxml not installed"
    )
    requires_speedparser = pytest.mark.skipif(
        importlib.util.find_spec("speedparser3") is None,
        reason="speedparser3 not installed",
    )
except ImportError:
    # Fallback: no-op decorators for plain nose runs
    def _noop(fn_or_reason=None):
        if callable(fn_or_reason):
            return fn_or_reason
        return lambda fn: fn

    requires_twisted = _noop
    requires_lxml = _noop
    requires_speedparser = _noop
    pytest = None


# ---------------------------------------------------------------------------
# PipelineTracer -- step-by-step diagnostic helper
# ---------------------------------------------------------------------------
class StepResult:
    """Outcome of a single pipeline step."""

    __slots__ = ("step", "module", "count", "error", "duration_ms")

    def __init__(self, step, module, count, error, duration_ms):
        self.step = step
        self.module = module
        self.count = count
        self.error = error
        self.duration_ms = duration_ms

    def __repr__(self):
        status = "FAIL: %s" % self.error if self.error else "OK (%d items)" % self.count
        return "<StepResult %s/%s: %s in %.1fms>" % (
            self.step,
            self.module,
            status,
            self.duration_ms,
        )


class PipelineTracer:
    """Wraps a SyncPipe chain and records per-step diagnostics.

    Usage::

        tracer = PipelineTracer()
        tracer.run_source("fetchdata", conf={...})
        tracer.run_step("sort", conf={...})
        tracer.run_step("count")
        print(tracer.report())
    """

    def __init__(self):
        self.steps = []
        self._source_items = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def run_source(self, module_name, conf=None, **kwargs):
        """Execute a *source* module (fetch, fetchdata, ...) and record the result."""
        from riko.collections import SyncPipe

        conf = conf or {}
        pipe = SyncPipe(module_name, conf=conf, **kwargs)
        self._source_items = self._record(module_name, module_name, pipe)
        return self

    def run_step(self, module_name, conf=None, **kwargs):
        """Execute a *transform/operator* step on the current items."""
        from riko.collections import SyncPipe

        conf = conf or {}
        pipe = SyncPipe(module_name, source=iter(self._source_items), conf=conf, **kwargs)
        self._source_items = self._record(module_name, module_name, pipe)
        return self

    @property
    def items(self):
        return list(self._source_items)

    @property
    def has_errors(self):
        return any(s.error is not None for s in self.steps)

    @property
    def failed_steps(self):
        return [s for s in self.steps if s.error is not None]

    def detect_empty_sources(self):
        """Return names of steps that produced zero items."""
        return [s.step for s in self.steps if s.count == 0 and s.error is None]

    def report(self):
        lines = ["Pipeline Diagnostic Report", "=" * 60]
        for s in self.steps:
            status = "FAIL: %s" % s.error if s.error else "%d items" % s.count
            lines.append(
                "  %-20s %-12s %8.1fms  %s"
                % (s.step, s.module, s.duration_ms, status)
            )
        empty = self.detect_empty_sources()
        if empty:
            lines.append("")
            lines.append("WARNING: steps with zero items: %s" % ", ".join(empty))
        if self.has_errors:
            lines.append("")
            lines.append("ERRORS detected in: %s" % ", ".join(s.step for s in self.failed_steps))
        lines.append("=" * 60)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _record(self, step_name, module_name, pipe):
        start = time.perf_counter()
        error = None
        items = []
        try:
            items = pipe.list
        except Exception as exc:
            error = exc
        elapsed = (time.perf_counter() - start) * 1000.0
        self.steps.append(StepResult(step_name, module_name, len(items), error, elapsed))
        return items
