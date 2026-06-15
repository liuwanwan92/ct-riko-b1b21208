# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandTab
"""
tests.test_partial_failure
~~~~~~~~~~~~~~~~~~~~~~~~~
Tests for partial and silent failure scenarios: invalid URLs, HTTP errors,
empty responses, parser fallbacks, and the PipelineTracer's ability to
diagnose which step failed.
"""
import unittest
import sys
import os
from unittest.mock import patch, MagicMock
from urllib.error import URLError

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
    local_url,
    FEED_XML,
    GIGS_JSON,
)


class TestFetchFailures(unittest.TestCase):
    """Verify that fetch errors surface correctly instead of being swallowed."""

    def test_fetch_invalid_file_url_raises(self):
        """Fetching a nonexistent file:// URL should raise."""
        from riko.utils import fetch

        with self.assertRaises(Exception):
            fetch("file:///definitely/does/not/exist.xml")

    def test_fetch_invalid_scheme_raises(self):
        """A completely invalid URL should raise."""
        from riko.utils import fetch

        with self.assertRaises(Exception):
            fetch("not_a_real_url://xxx")

    def test_opener_http_error_becomes_urlerror(self):
        """HTTPError is caught and re-raised as URLError with descriptive msg."""
        from riko.utils import opener

        with patch("riko.utils.urlopen") as mock_open:
            from urllib.error import HTTPError

            mock_open.side_effect = HTTPError(
                "http://example.com/x", 404, "Not Found", {}, None
            )
            with self.assertRaises(URLError) as ctx:
                opener("http://example.com/x")
            self.assertIn("404", str(ctx.exception.reason))

    def test_opener_url_error_reraises(self):
        """URLError is caught and re-raised with the URL in the message."""
        from riko.utils import opener

        with patch("riko.utils.urlopen") as mock_open:
            mock_open.side_effect = URLError("connection refused")
            with self.assertRaises(URLError) as ctx:
                opener("http://example.com/x")
            self.assertIn("example.com", str(ctx.exception.reason))


class TestParseRSSFallback(unittest.TestCase):
    """Document parse_rss silent fallback behaviour."""

    def test_parse_rss_with_valid_url(self):
        """parse_rss works normally with a valid local feed."""
        from riko.parsers import parse_rss

        parsed = parse_rss(FEED_XML)
        self.assertIn("entries", parsed)
        self.assertGreater(len(parsed["entries"]), 0)

    def test_parse_rss_fallback_on_url_error(self):
        """When fetch() raises URLError, parse_rss falls back to rssparser.parse().
        This fallback is SILENT -- no logging occurs."""
        from riko.parsers import parse_rss

        # Use a URL that will cause fetch() to fail but rssparser.parse()
        # might try to handle (and also fail for file:// URLs)
        # We just verify the fallback path is reached without crashing
        with patch("riko.parsers.fetch") as mock_fetch:
            mock_fetch.side_effect = URLError("network down")
            # The fallback calls rssparser.parse(url) directly
            with patch("riko.parsers.rssparser") as mock_rss:
                mock_rss.parse.return_value = {"entries": [], "bozo_exception": None}
                parsed = parse_rss("http://example.com/feed.xml")
                mock_rss.parse.assert_called_once_with("http://example.com/feed.xml")
                self.assertIn("entries", parsed)


class TestGenEntriesBozo(unittest.TestCase):
    """gen_entries should raise on bozo_exception."""

    def test_gen_entries_raises_on_bozo(self):
        from riko.utils import gen_entries

        parsed = {"bozo_exception": ValueError("bad xml"), "entries": []}
        with self.assertRaises(Exception):
            list(gen_entries(parsed))

    def test_gen_entries_yields_items(self):
        from riko.utils import gen_entries

        parsed = {
            "entries": [
                {
                    "title": "test",
                    "link": "http://x.com",
                    "published_parsed": (2024, 1, 1, 0, 0, 0, 0, 0, 0),
                }
            ]
        }
        items = list(gen_entries(parsed))
        self.assertEqual(len(items), 1)
        self.assertIn("pubDate", items[0])
        self.assertIn("y:published", items[0])


class TestSyncCollectionFailure(unittest.TestCase):
    """SyncCollection behavior when some sources fail."""

    def test_collection_with_one_bad_source(self):
        """If one source in a SyncCollection raises, the whole fetch fails
        because multiplex (chain.from_iterable) propagates exceptions."""
        from riko.collections import SyncCollection

        sources = [
            {"url": {"value": FEED_XML}},
            {"url": {"value": "file:///nonexistent.xml"}},
        ]
        sc = SyncCollection(sources, parallel=True)
        with self.assertRaises(Exception):
            sc.list

    def test_sync_collection_chunksize_not_set_when_not_parallel(self):
        """SyncCollection(parallel=False) does NOT set self.chunksize.
        This is a known design issue -- fetch() guards with `if self.parallel`
        so it works, but the attribute is missing."""
        from riko.collections import SyncCollection

        sources = [{"url": {"value": FEED_XML}}]
        sc = SyncCollection(sources, parallel=False)
        self.assertFalse(hasattr(sc, "chunksize"))


class TestEmptySourceBehavior(unittest.TestCase):
    """Document how empty sources are handled."""

    def test_empty_generator_produces_no_items(self):
        """An empty source silently produces zero items in the chain."""
        from riko.utils import multiplex

        sources = [iter([]), iter([1, 2]), iter([])]
        result = list(multiplex(sources))
        self.assertEqual(result, [1, 2])

    def test_multiplex_all_empty(self):
        from riko.utils import multiplex

        sources = [iter([]), iter([])]
        result = list(multiplex(sources))
        self.assertEqual(result, [])


class TestStrconcatWithNone(unittest.TestCase):
    """strconcat handles None/empty parts gracefully."""

    def test_strconcat_skips_none_parts(self):
        from riko.modules.strconcat import pipe

        item = {"word": "hello"}
        part = [{"subkey": "word"}, {"value": None}, {"value": " world"}]
        result = next(pipe(item, conf={"part": part}))
        self.assertEqual(result["strconcat"], "hello world")

    def test_strconcat_all_none(self):
        """Direct parser call with all None parts produces empty string."""
        from riko.modules.strconcat import parser

        result = parser(None, [None, None, None])
        self.assertEqual(result, "")


class TestDiagnosticCapturesErrors(unittest.TestCase):
    """PipelineTracer captures failures at each step."""

    def test_tracer_captures_fetch_error(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        self.assertTrue(t.has_errors)
        self.assertEqual(len(t.failed_steps), 1)
        self.assertIsNotNone(t.steps[0].error)

    def test_tracer_continues_after_error(self):
        """Even if the source step fails, subsequent steps still run
        (with empty items)."""
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        t.run_step("count")
        self.assertEqual(len(t.steps), 2)
        # The count step should have run (on empty items)
        self.assertEqual(t.steps[1].count, 1)  # count always yields 1 item
        self.assertEqual(t.items, [{"count": 0}])

    def test_tracer_detects_empty_after_filter(self):
        """Filter that blocks all items produces [None] due to @operator wrapping.
        This documents the 'empty result treated as success' behaviour."""
        t = PipelineTracer()
        t.run_source("fetchdata", conf={"url": GIGS_JSON, "path": "value.items"})
        t.run_step(
            "filter",
            conf={
                "rule": [
                    {"field": "title", "value": "XYZNONEXISTENT", "op": "contains"}
                ],
                "mode": "permit",
            },
        )
        # @operator yields [None] when stream is empty
        self.assertEqual(t.steps[1].count, 1)
        self.assertEqual(t.items, [None])

    def test_tracer_report_includes_error_detail(self):
        t = PipelineTracer()
        t.run_source("fetch", conf={"url": "file:///nonexistent.xml"})
        report = t.report()
        self.assertIn("FAIL", report)
        self.assertIn("ERRORS", report)


if __name__ == "__main__":
    unittest.main()
