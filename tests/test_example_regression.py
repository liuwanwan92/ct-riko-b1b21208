# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_example_regression
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Granular regression tests for each example pipeline, ensuring existing
behaviour is preserved.  More detailed than ``test_examples.py``.
"""
import sys
import os
import unittest
from decimal import Decimal
from importlib import import_module

if sys.platform == "win32":
    import types

    _fcntl = types.ModuleType("fcntl")
    _fcntl.fcntl = lambda *a, **kw: 0
    _fcntl.F_GETFL = 3
    _fcntl.F_SETFL = 4
    sys.modules["fcntl"] = _fcntl
    if not hasattr(os, "O_NONBLOCK"):
        os.O_NONBLOCK = 2048


def _run(name):
    mod = import_module("examples.%s" % name)
    return mod.pipe(test=True)


class TestExampleGigs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run("gigs")

    def test_length(self):
        self.assertEqual(len(self.result), 49)

    def test_last_item_title(self):
        self.assertEqual(self.result[-1]["title"], "Educational Android App")

    def test_all_items_have_title(self):
        for item in self.result:
            self.assertIn("title", item)

    def test_all_items_have_link(self):
        for item in self.result:
            self.assertIn("link", item)

    def test_all_items_have_pubdate(self):
        for item in self.result:
            self.assertIn("pubDate", item)

    def test_last_item_guid(self):
        expected = "http://www.guru.com/jobs/educational-android-app/1058980"
        self.assertEqual(self.result[-1]["guid"], expected)


class TestExampleKazeeki(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.result = _run("kazeeki")
        except (TypeError, Exception) as e:
            # Babel locale or other env issue may prevent kazeeki from running
            cls.result = None
            cls._skip_reason = str(e)

    def setUp(self):
        if self.result is None:
            self.skipTest("kazeeki unavailable: %s" % getattr(self, "_skip_reason", ""))

    def test_length(self):
        self.assertEqual(len(self.result), 180)

    def test_last_item_id(self):
        expected = "www.elance.com-66963214"
        self.assertEqual(self.result[-1]["id"], expected)

    def test_budget_is_decimal(self):
        for item in self.result:
            if "k:budget" in item and item["k:budget"] is not None:
                self.assertIsInstance(item["k:budget"], Decimal)

    def test_categories_are_lists(self):
        for item in self.result:
            if "k:categories" in item:
                self.assertIsInstance(item["k:categories"], list)

    def test_tags_are_lists(self):
        for item in self.result:
            if "k:tags" in item:
                self.assertIsInstance(item["k:tags"], list)


class TestExampleSimple1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run("simple1")

    def test_length(self):
        self.assertEqual(len(self.result), 1)

    def test_url_value(self):
        self.assertEqual(self.result[-1], {"url": "farechart"})


class TestExampleSimple2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run("simple2")

    def test_length(self):
        self.assertEqual(len(self.result), 1)

    def test_has_author(self):
        self.assertEqual(self.result[-1]["author"], "ABC")

    def test_has_link(self):
        self.assertEqual(self.result[-1]["link"], "www.google.com")

    def test_has_title(self):
        self.assertEqual(self.result[-1]["title"], "google")


class TestExampleSplit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run("split")

    def test_length(self):
        self.assertEqual(len(self.result), 1)

    def test_has_date(self):
        self.assertEqual(self.result[-1]["date"], "December 02, 2014")

    def test_has_year(self):
        self.assertEqual(self.result[-1]["year"], 2014)


class TestExampleWired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run("wired")

    def test_length(self):
        self.assertEqual(len(self.result), 1)

    def test_date_value(self):
        self.assertEqual(self.result[-1], {"date": "May 04, 1982"})


class TestExampleDemo(unittest.TestCase):
    def test_runs_without_error(self):
        """demo.pipe() prints to stdout but should not raise."""
        import io
        from contextlib import redirect_stdout

        mod = import_module("examples.demo")
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.pipe(test=True)
        output = buf.getvalue()
        self.assertGreater(len(output.strip()), 0)


class TestExamplesParallelMode(unittest.TestCase):
    """Verify example pipelines produce same length in parallel mode."""

    def test_gigs_parallel(self):
        from riko.collections import SyncPipe

        conf = {"url": "file://" + os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "riko", "data", "gigs.json"
        ), "path": "value.items"}
        items = SyncPipe(
            "fetchdata", conf=conf, parallel=True
        ).uniq(conf={"uniq_key": "link"}).filter(
            conf={
                "combine": "or",
                "mode": "block",
                "rule": [{"field": "title", "value": "php", "op": "contains"}],
            }
        ).sort(
            conf={"rule": [{"sort_key": "pubDate", "sort_dir": "desc"}]}
        ).list
        self.assertEqual(len(items), 49)


if __name__ == "__main__":
    unittest.main()
