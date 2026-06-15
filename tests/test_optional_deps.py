# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_optional_deps
~~~~~~~~~~~~~~~~~~~~~~~~
Tests verifying that parser fallback works correctly regardless of which
optional dependencies are installed (lxml, speedparser3, Twisted, treq).
"""
import sys
import os
import unittest
import importlib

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
    FEED_XML,
    GIGS_JSON,
    CNN_HTML,
    PLACES_XML,
    SCHOOLS_XML,
    requires_lxml,
    requires_speedparser,
    requires_twisted,
)


def _has(module_name):
    return importlib.util.find_spec(module_name) is not None


class TestEtreeAvailability(unittest.TestCase):
    """At least one ElementTree implementation must be available."""

    def test_etree_available(self):
        from riko.parsers import etree

        self.assertIsNotNone(etree)
        # Must have basic API
        self.assertTrue(
            hasattr(etree, "parse") or hasattr(etree, "fromstring")
        )

    def test_which_etree_is_active(self):
        """Document which etree implementation riko is using."""
        from riko.parsers import etree

        name = etree.__name__
        # Should be one of: lxml.etree, xml.etree.cElementTree, xml.etree.ElementTree
        valid = any(
            v in name
            for v in ["lxml", "cElementTree", "ElementTree"]
        )
        self.assertTrue(valid, "Unexpected etree: %s" % name)


class TestXMLParsing(unittest.TestCase):
    """xml2etree works with whatever parser is installed."""

    def test_xml2etree_parses_xml(self):
        from riko.parsers import xml2etree
        from riko.utils import fetch

        with fetch(FEED_XML) as f:
            tree = xml2etree(f, xml=True)
        self.assertIsNotNone(tree)
        root = tree.getroot()
        self.assertIsNotNone(root)

    def test_xml2etree_html_mode(self):
        from riko.parsers import xml2etree
        from riko.utils import fetch

        with fetch(CNN_HTML) as f:
            tree = xml2etree(f, xml=False, html5=False)
        self.assertIsNotNone(tree)

    def test_any2dict_xml(self):
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(PLACES_XML) as f:
            result = any2dict(f, ext="xml", path="appointment")
        self.assertIsInstance(result, dict)
        self.assertIn("subject", result)
        self.assertEqual(result["subject"], "Bring pizza home")

    def test_any2dict_json(self):
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(GIGS_JSON) as f:
            result = any2dict(f, ext="json", path="value.items")
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        self.assertIn("title", result[0])

    def test_any2dict_invalid_type_raises(self):
        from riko.parsers import any2dict
        from io import BytesIO

        with self.assertRaises(TypeError):
            any2dict(BytesIO(b""), ext="yaml")


class TestRSSParser(unittest.TestCase):
    """Either speedparser3 or feedparser must be available."""

    def test_rssparser_available(self):
        from riko.parsers import rssparser

        self.assertIsNotNone(rssparser)
        self.assertTrue(hasattr(rssparser, "parse"))

    def test_which_rss_parser_active(self):
        """Document which RSS parser is active."""
        from riko import parsers

        if parsers.speedparser is not None:
            self.assertEqual(parsers.rssparser.__name__, "speedparser3")
        else:
            self.assertIn("feedparser", parsers.rssparser.__name__)

    def test_parse_rss_with_installed_parser(self):
        from riko.parsers import parse_rss

        parsed = parse_rss(FEED_XML)
        self.assertIn("entries", parsed)
        self.assertGreater(len(parsed["entries"]), 0)
        self.assertIn("title", parsed["entries"][0])

    @requires_speedparser
    def test_speedparser_if_available(self):
        """When speedparser3 is installed, it should be the active parser."""
        from riko import parsers

        self.assertIsNotNone(parsers.speedparser)
        self.assertEqual(parsers.rssparser, parsers.speedparser)

    def test_feedparser_fallback(self):
        """feedparser is always a valid fallback."""
        import feedparser

        parsed = feedparser.parse(FEED_XML.replace("file://", ""))
        self.assertIn("entries", parsed)


class TestXPath(unittest.TestCase):
    """xpath() works with or without lxml."""

    def test_xpath_with_slash_path(self):
        """xpath() uses slash-separated paths (native lxml xpath syntax)."""
        from riko.parsers import xpath, xml2etree
        from riko.utils import fetch

        with fetch(SCHOOLS_XML) as f:
            tree = xml2etree(f, xml=True)
        root = tree.getroot()
        # Use slash-separated path (works with both lxml and ElementTree)
        elements = list(xpath(root, "data/row"))
        self.assertGreater(len(elements), 0)

    @requires_lxml
    def test_lxml_xpath_support(self):
        """When lxml is installed, xpath() uses native lxml xpath."""
        from lxml import etree

        from riko.utils import fetch

        with fetch(FEED_XML) as f:
            tree = etree.parse(f)
        root = tree.getroot()
        # lxml supports full xpath syntax
        result = root.xpath("//item/title")
        self.assertGreater(len(result), 0)


class TestHTMLParser(unittest.TestCase):
    """HTML parsing works with lxml.html or html5lib."""

    def test_html_parser_available(self):
        """At least one HTML parser must be available."""
        from riko import parsers

        has_lxml_html = _has("lxml")
        has_html5lib = _has("html5lib")
        self.assertTrue(
            has_lxml_html or has_html5lib,
            "No HTML parser available",
        )

    def test_get_text_strips_html(self):
        from riko.parsers import get_text

        result = get_text("<b>hello</b> world")
        self.assertIn("hello", result)
        self.assertIn("world", result)
        self.assertNotIn("<b>", result)


class TestTwistedAvailability(unittest.TestCase):
    """Twisted-dependent code degrades gracefully."""

    def test_issync_isasync_complementary(self):
        from riko.bado import _issync, _isasync

        self.assertIsInstance(_issync, bool)
        self.assertIsInstance(_isasync, bool)
        self.assertNotEqual(_issync, _isasync)

    def test_react_callable(self):
        from riko.bado import react

        self.assertTrue(callable(react))

    def test_react_is_noop_without_twisted(self):
        """When Twisted is not installed, react() is a no-op."""
        from riko.bado import _issync, react

        if _issync:
            # Should be a lambda that returns None
            result = react(lambda r: None)
            self.assertIsNone(result)

    def test_coroutine_available(self):
        from riko.bado import coroutine

        self.assertTrue(callable(coroutine))

    def test_return_value_available(self):
        from riko.bado import return_value

        self.assertTrue(callable(return_value))


if __name__ == "__main__":
    unittest.main()
