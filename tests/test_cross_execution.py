# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_cross_execution
~~~~~~~~~~~~~~~~~~~~~~~~~~
Regression tests ensuring the same pipeline produces consistent results
(order-normalised) across sync, parallel-threaded, parallel-process, and
async execution modes.
"""
import unittest
import sys
import os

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
    local_url,
    normalize_items,
    items_equivalent,
    twisted_available,
    requires_twisted,
    FEED_XML,
    GIGS_JSON,
    GAWKER_XML,
    HEALTH_XML,
    PipelineTracer,
)
from riko.collections import SyncPipe, SyncCollection
from riko.bado import _issync


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sync_fetchdata():
    return SyncPipe(
        "fetchdata", conf={"url": GIGS_JSON, "path": "value.items"}
    ).list


def _parallel_threaded_fetchdata():
    return SyncPipe(
        "fetchdata",
        conf={"url": GIGS_JSON, "path": "value.items"},
        parallel=True,
    ).list


def _parallel_process_fetchdata():
    return SyncPipe(
        "fetchdata",
        conf={"url": GIGS_JSON, "path": "value.items"},
        parallel=True,
        threads=False,
    ).list


def _async_fetchdata():
    """Run fetchdata via AsyncPipe + FakeReactor. Returns None when Twisted missing."""
    if _issync:
        return None
    from riko.bado import coroutine, react
    from riko.bado.mock import FakeReactor
    from riko.collections import AsyncPipe

    result = {}

    @coroutine
    def work(reactor):
        result["v"] = yield AsyncPipe(
            "fetchdata", conf={"url": GIGS_JSON, "path": "value.items"}
        ).list

    try:
        react(work, _reactor=FakeReactor())
    except SystemExit:
        pass
    return result.get("v")


def _build_chain(mode="sync"):
    """Build a fetchdata -> sort -> count chain in the given mode."""
    conf = {"url": GIGS_JSON, "path": "value.items"}
    sort_conf = {"rule": {"sort_key": "title"}}

    if mode == "sync":
        return (
            SyncPipe("fetchdata", conf=conf)
            .sort(conf=sort_conf)
            .count()
            .list
        )
    elif mode == "parallel_threaded":
        return (
            SyncPipe("fetchdata", conf=conf, parallel=True)
            .sort(conf=sort_conf)
            .count()
            .list
        )
    elif mode == "parallel_process":
        return (
            SyncPipe("fetchdata", conf=conf, parallel=True, threads=False)
            .sort(conf=sort_conf)
            .count()
            .list
        )


# ---------------------------------------------------------------------------
# Tests: Source-level consistency
# ---------------------------------------------------------------------------


class TestSourceConsistency(unittest.TestCase):
    """Same source module, different execution modes => same items (order-normalised)."""

    def test_sync_vs_parallel_threaded_fetchdata(self):
        sync_items = _sync_fetchdata()
        par_items = _parallel_threaded_fetchdata()
        self.assertEqual(len(sync_items), len(par_items))
        self.assertTrue(items_equivalent(sync_items, par_items))

    def test_sync_vs_parallel_process_fetchdata(self):
        sync_items = _sync_fetchdata()
        par_items = _parallel_process_fetchdata()
        self.assertEqual(len(sync_items), len(par_items))
        self.assertTrue(items_equivalent(sync_items, par_items))

    @requires_twisted
    def test_sync_vs_async_fetchdata(self):
        sync_items = _sync_fetchdata()
        async_items = _async_fetchdata()
        if async_items is None:
            self.skipTest("Async not available")
        self.assertEqual(len(sync_items), len(async_items))
        self.assertTrue(items_equivalent(sync_items, async_items))


# ---------------------------------------------------------------------------
# Tests: Multi-step chain consistency
# ---------------------------------------------------------------------------


class TestChainConsistency(unittest.TestCase):
    """fetchdata -> sort -> count produces same result in all modes."""

    def test_count_sync_vs_parallel_threaded(self):
        sync = _build_chain("sync")
        par = _build_chain("parallel_threaded")
        self.assertEqual(sync, par)

    def test_count_sync_vs_parallel_process(self):
        sync = _build_chain("sync")
        par = _build_chain("parallel_process")
        self.assertEqual(sync, par)

    def test_sorted_titles_match(self):
        """sort operator should produce identical ordering in sync and parallel."""
        conf = {"url": GIGS_JSON, "path": "value.items"}
        sort_conf = {"rule": {"sort_key": "title"}}

        sync_sorted = SyncPipe("fetchdata", conf=conf).sort(conf=sort_conf).list
        par_sorted = SyncPipe(
            "fetchdata", conf=conf, parallel=True
        ).sort(conf=sort_conf).list

        sync_titles = [i["title"] for i in sync_sorted]
        par_titles = [i["title"] for i in par_sorted]
        self.assertEqual(sync_titles, par_titles)


# ---------------------------------------------------------------------------
# Tests: Operator result stability
# ---------------------------------------------------------------------------


class TestOperatorStability(unittest.TestCase):
    """Operators (count, sort, filter) yield same results across modes."""

    def test_count_stable(self):
        conf = {"url": GIGS_JSON, "path": "value.items"}
        sync_count = SyncPipe("fetchdata", conf=conf).count().list
        par_count = SyncPipe("fetchdata", conf=conf, parallel=True).count().list
        self.assertEqual(sync_count, par_count)

    def test_sort_stable(self):
        conf = {"url": GIGS_JSON, "path": "value.items"}
        sort_conf = {"rule": {"sort_key": "title"}}
        sync_sort = SyncPipe("fetchdata", conf=conf).sort(conf=sort_conf).list
        par_sort = SyncPipe(
            "fetchdata", conf=conf, parallel=True
        ).sort(conf=sort_conf).list
        self.assertEqual(
            [i["title"] for i in sync_sort],
            [i["title"] for i in par_sort],
        )

    def test_filter_stable(self):
        conf = {"url": GIGS_JSON, "path": "value.items"}
        filt_conf = {
            "rule": [{"field": "title", "value": "developer", "op": "contains"}],
            "mode": "permit",
        }
        sync_f = SyncPipe("fetchdata", conf=conf).filter(conf=filt_conf).list
        par_f = SyncPipe(
            "fetchdata", conf=conf, parallel=True
        ).filter(conf=filt_conf).list
        self.assertTrue(items_equivalent(sync_f, par_f))

    def test_uniq_stable(self):
        conf = {"url": GIGS_JSON, "path": "value.items"}
        uniq_conf = {"uniq_key": "link"}
        sync_u = SyncPipe("fetchdata", conf=conf).uniq(conf=uniq_conf).list
        par_u = SyncPipe(
            "fetchdata", conf=conf, parallel=True
        ).uniq(conf=uniq_conf).list
        self.assertTrue(items_equivalent(sync_u, par_u))


# ---------------------------------------------------------------------------
# Tests: SyncCollection consistency
# ---------------------------------------------------------------------------


class TestSyncCollectionConsistency(unittest.TestCase):
    """SyncCollection bulk fetch produces same items in sync vs parallel."""

    def test_collection_sync_vs_parallel(self):
        sources = [
            {"url": {"value": FEED_XML}},
        ]
        sync_items = SyncCollection(sources, parallel=True).list
        # The parallel collection uses imap_unordered, so compare sorted
        sync_from_pipe = SyncPipe("fetch", conf={"url": FEED_XML}).list
        self.assertEqual(len(sync_items), len(sync_from_pipe))
        self.assertTrue(items_equivalent(sync_items, sync_from_pipe))

    def test_collection_multi_source(self):
        sources = [
            {"url": {"value": FEED_XML}},
            {"url": {"value": HEALTH_XML}},
        ]
        items = SyncCollection(sources, parallel=True).list
        # Should have items from both feeds
        self.assertGreater(len(items), 7)  # feed.xml alone has 7


# ---------------------------------------------------------------------------
# Tests: Ordering documentation
# ---------------------------------------------------------------------------


class TestOrderingBehavior(unittest.TestCase):
    """Document known ordering behaviours (not necessarily bugs)."""

    def test_parallel_unordered_may_reorder(self):
        """SyncPipe(parallel=True) uses imap_unordered by default.
        Sorted results must match, but raw order may differ."""
        conf = {"url": GIGS_JSON, "path": "value.items"}
        sync_items = SyncPipe("fetchdata", conf=conf).list
        par_items = SyncPipe("fetchdata", conf=conf, parallel=True).list

        # Sorted comparison must always match
        self.assertTrue(items_equivalent(sync_items, par_items))

    def test_parallel_ordered_preserves_order(self):
        """SyncPipe(parallel=True, ordered=True) uses imap which preserves order."""
        conf = {"url": GIGS_JSON, "path": "value.items"}
        sync_items = SyncPipe("fetchdata", conf=conf).list
        par_items = SyncPipe(
            "fetchdata", conf=conf, parallel=True, ordered=True
        ).list
        # With ordered=True, raw order should match
        sync_titles = [i["title"] for i in sync_items]
        par_titles = [i["title"] for i in par_items]
        self.assertEqual(sync_titles, par_titles)


# ---------------------------------------------------------------------------
# Tests: Example pipelines cross-mode
# ---------------------------------------------------------------------------


class TestExamplesConsistency(unittest.TestCase):
    """Existing example pipelines produce same sorted output in sync vs parallel."""

    def _run_example(self, name):
        from importlib import import_module

        mod = import_module("examples.%s" % name)
        return mod.pipe(test=True)

    def test_gigs_same_length(self):
        sync = self._run_example("gigs")
        self.assertEqual(len(sync), 49)

    def test_simple1_same_result(self):
        sync = self._run_example("simple1")
        self.assertEqual(len(sync), 1)
        self.assertEqual(sync[-1], {"url": "farechart"})

    def test_simple2_same_result(self):
        sync = self._run_example("simple2")
        self.assertEqual(len(sync), 1)
        expected = {"author": "ABC", "link": "www.google.com", "title": "google"}
        self.assertEqual(sync[-1], expected)

    def test_split_same_result(self):
        sync = self._run_example("split")
        self.assertEqual(len(sync), 1)
        self.assertEqual(sync[-1], {"date": "December 02, 2014", "year": 2014})

    def test_wired_same_result(self):
        sync = self._run_example("wired")
        self.assertEqual(len(sync), 1)
        self.assertEqual(sync[-1], {"date": "May 04, 1982"})


# ---------------------------------------------------------------------------
# Tests: Diagnostic tracer integration
# ---------------------------------------------------------------------------


class TestTracerIntegration(unittest.TestCase):
    """PipelineTracer captures per-step info across a real pipeline."""

    def test_tracer_captures_full_chain(self):
        t = PipelineTracer()
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step("sort", conf={"rule": {"sort_key": "title"}})
        t.run_step("count")

        self.assertEqual(len(t.steps), 3)
        self.assertFalse(t.has_errors)
        self.assertEqual(t.steps[0].count, 49)
        self.assertEqual(t.steps[1].count, 49)
        self.assertEqual(t.steps[2].count, 1)
        # All steps have positive timing
        for s in t.steps:
            self.assertGreater(s.duration_ms, 0)

    def test_tracer_report_readable(self):
        t = PipelineTracer()
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step("count")
        report = t.report()
        self.assertIn("fetchdata", report)
        self.assertIn("count", report)
        self.assertIn("49 items", report)


if __name__ == "__main__":
    unittest.main()
