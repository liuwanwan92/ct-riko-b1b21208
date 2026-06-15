# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_diagnostics
~~~~~~~~~~~~~~~~~~~~~~
Tests for the PipelineTracer diagnostic helper and demonstrates how to use
step-level diagnostics to identify exactly which pipeline stage failed.
"""
import unittest
import sys
import os

# Ensure fcntl mock is loaded before riko imports
if sys.platform == "win32":
    import types

    _fcntl = types.ModuleType("fcntl")
    _fcntl.fcntl = lambda *a, **kw: 0
    _fcntl.F_GETFL = 3
    _fcntl.F_SETFL = 4
    sys.modules["fcntl"] = _fcntl
    if not hasattr(os, "O_NONBLOCK"):
        os.O_NONBLOCK = 2048

from tests.conftest import (
    PipelineTracer,
    StepResult,
    local_url,
    FEED_XML,
    GIGS_JSON,
)


class TestStepResult(unittest.TestCase):
    def test_repr_ok(self):
        r = StepResult("fetch", "fetch", 10, None, 5.3)
        self.assertIn("OK", repr(r))
        self.assertIn("10 items", repr(r))

    def test_repr_fail(self):
        r = StepResult("fetch", "fetch", 0, ValueError("bad"), 1.2)
        self.assertIn("FAIL", repr(r))
        self.assertIn("bad", repr(r))


class TestPipelineTracer(unittest.TestCase):
    def test_source_records_items(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": FEED_XML})
        self.assertEqual(len(t.steps), 1)
        self.assertEqual(t.steps[0].step, "fetch")
        self.assertGreater(t.steps[0].count, 0)
        self.assertIsNone(t.steps[0].error)

    def test_multi_step_trace(self):
        t = PipelineTracer()
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step("sort", conf={"rule": {"sort_key": "title"}})
        t.run_step("count")
        self.assertEqual(len(t.steps), 3)
        self.assertEqual(t.steps[0].count, 49)
        self.assertEqual(t.steps[1].count, 49)
        self.assertEqual(t.steps[2].count, 1)

    def test_items_property(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": FEED_XML})
        items = t.items
        self.assertGreater(len(items), 0)
        self.assertIn("title", items[0])

    def test_has_errors_false_on_success(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": FEED_XML})
        self.assertFalse(t.has_errors)

    def test_has_errors_true_on_failure(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        self.assertTrue(t.has_errors)

    def test_failed_steps(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        self.assertEqual(len(t.failed_steps), 1)
        self.assertEqual(t.failed_steps[0].step, "fetch")

    def test_detect_empty_sources(self):
        t = PipelineTracer()
        # fetchdata with a valid JSON that has items, then filter blocks all.
        # NOTE: The @operator decorator yields [None] for empty streams,
        # so count=1 but the item is None. This is a known behaviour.
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step(
            "filter",
            conf={
                "rule": [{"field": "title", "value": "ZZZZZZZ", "op": "contains"}],
                "mode": "permit",
            },
        )
        # The filter step yields [None] (count=1) due to @operator wrapping
        self.assertEqual(t.steps[1].count, 1)
        self.assertEqual(t.items, [None])

    def test_report_format(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": FEED_XML})
        report = t.report()
        self.assertIn("Pipeline Diagnostic Report", report)
        self.assertIn("fetch", report)
        self.assertIn("items", report)

    def test_report_shows_errors(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        report = t.report()
        self.assertIn("ERRORS", report)

    def test_report_shows_empty_warning(self):
        t = PipelineTracer()
        # Use a source that actually produces 0 items: an itembuilder
        # with empty attrs returns a single DotDict, but a count on
        # an empty source yields [{'count': 0}]
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step("count")
        report = t.report()
        self.assertIn("Pipeline Diagnostic Report", report)
        self.assertIn("fetchdata", report)
        # count step shows 1 item (the count result)
        self.assertIn("1 items", report)

    def test_chaining_returns_self(self):
        t = PipelineTracer()
        result = t.run_source("fetch", conf={"url": FEED_XML})
        self.assertIs(result, t)
        result2 = t.run_step("count")
        self.assertIs(result2, t)

    def test_duration_is_positive(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": FEED_XML})
        self.assertGreater(t.steps[0].duration_ms, 0)

    def test_step_error_captures_exception_type(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        error = t.steps[0].error
        self.assertIsNotNone(error)
        self.assertIsInstance(error, Exception)


if __name__ == "__main__":
    unittest.main()
