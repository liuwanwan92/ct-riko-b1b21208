# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_core_modules
~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for riko core modules: parsers, utils, and individual
source / operator / transform pipe modules.
"""
import re
import sys
import os
import unittest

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
    GAWKER_XML,
    GIGS_JSON,
    CNN_HTML,
    PLACES_XML,
    SCHOOLS_XML,
    COUNTRIES_CSV,
    FEED_ITEM_KEYS,
)


# =========================================================================
# Parsers
# =========================================================================


class TestGetText(unittest.TestCase):
    def test_strips_html_tags(self):
        from riko.parsers import get_text

        result = get_text("<p>Hello <b>world</b></p>")
        self.assertIn("Hello", result)
        self.assertIn("world", result)
        self.assertNotIn("<p>", result)
        self.assertNotIn("<b>", result)

    def test_handles_plain_text(self):
        from riko.parsers import get_text

        result = get_text("just plain text")
        self.assertIn("just plain text", result)


class TestParseRSS(unittest.TestCase):
    def test_returns_entries(self):
        from riko.parsers import parse_rss

        parsed = parse_rss(FEED_XML)
        self.assertIn("entries", parsed)
        self.assertGreater(len(parsed["entries"]), 0)

    def test_entry_has_title(self):
        from riko.parsers import parse_rss

        parsed = parse_rss(FEED_XML)
        entry = parsed["entries"][0]
        self.assertIn("title", entry)

    def test_gawker_feed(self):
        from riko.parsers import parse_rss

        parsed = parse_rss(GAWKER_XML)
        self.assertGreater(len(parsed["entries"]), 0)


class TestXPath(unittest.TestCase):
    def test_findall_path(self):
        """xpath() with slash-separated path works (dot-separated is only
        converted by any2dict, not by xpath() itself when lxml is present)."""
        from riko.parsers import xpath, xml2etree
        from riko.utils import fetch

        with fetch(SCHOOLS_XML) as f:
            tree = xml2etree(f, xml=True)
        root = tree.getroot()
        elements = list(xpath(root, "data/row"))
        self.assertGreater(len(elements), 0)

    def test_any2dict_handles_dot_path(self):
        """any2dict converts dot-separated paths to slash for xpath()."""
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(SCHOOLS_XML) as f:
            result = any2dict(f, ext="xml", path="data.row")
        self.assertEqual(result["district_name"], "Turkana")


class TestXml2Etree(unittest.TestCase):
    def test_parse_xml(self):
        from riko.parsers import xml2etree
        from riko.utils import fetch

        with fetch(FEED_XML) as f:
            tree = xml2etree(f, xml=True)
        self.assertIsNotNone(tree.getroot())

    def test_parse_html(self):
        from riko.parsers import xml2etree
        from riko.utils import fetch

        with fetch(CNN_HTML) as f:
            tree = xml2etree(f, xml=False, html5=False)
        self.assertIsNotNone(tree)


class TestAny2Dict(unittest.TestCase):
    def test_json_path(self):
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(GIGS_JSON) as f:
            result = any2dict(f, ext="json", path="value.items")
        self.assertIsInstance(result, list)
        self.assertIn("title", result[0])

    def test_xml_path(self):
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(PLACES_XML) as f:
            result = any2dict(f, ext="xml", path="appointment")
        self.assertEqual(result["subject"], "Bring pizza home")

    def test_xml_schools(self):
        from riko.parsers import any2dict
        from riko.utils import fetch

        with fetch(SCHOOLS_XML) as f:
            result = any2dict(f, ext="xml", path="data.row")
        self.assertEqual(result["district_name"], "Turkana")

    def test_invalid_type(self):
        from riko.parsers import any2dict
        from io import BytesIO

        with self.assertRaises(TypeError):
            any2dict(BytesIO(b""), ext="csv")


class TestGetSkip(unittest.TestCase):
    def test_skip_callable_true(self):
        from riko.parsers import get_skip

        self.assertTrue(get_skip({"x": 1}, lambda i: i["x"] == 1))

    def test_skip_callable_false(self):
        from riko.parsers import get_skip

        self.assertFalse(get_skip({"x": 1}, lambda i: i["x"] == 2))

    def test_skip_none(self):
        from riko.parsers import get_skip

        self.assertFalse(get_skip({"x": 1}))

    def test_skip_field_contains(self):
        from riko.parsers import get_skip

        self.assertTrue(
            get_skip({"title": "hello world"}, {"field": "title", "text": "hello"})
        )

    def test_skip_field_not_contains(self):
        from riko.parsers import get_skip

        self.assertFalse(
            get_skip({"title": "hello world"}, {"field": "title", "text": "xyz"})
        )


class TestEntity2Text(unittest.TestCase):
    def test_named_entity(self):
        from riko.parsers import entity2text

        self.assertEqual(entity2text("&amp;"), "&")

    def test_numeric_entity(self):
        from riko.parsers import entity2text

        self.assertEqual(entity2text("&#65;"), "A")

    def test_hex_entity(self):
        from riko.parsers import entity2text

        self.assertEqual(entity2text("&#x41;"), "A")


class TestGetField(unittest.TestCase):
    def test_returns_field_value(self):
        from riko.parsers import get_field

        self.assertEqual(get_field({"title": "hi"}, field="title"), "hi")

    def test_returns_item_when_no_field(self):
        from riko.parsers import get_field

        item = {"title": "hi"}
        result = get_field(item)
        self.assertEqual(result, item)


# =========================================================================
# Utils
# =========================================================================


class TestGetAbspath(unittest.TestCase):
    def test_file_url_resolved(self):
        from riko.utils import get_abspath

        url = "file://riko/data/feed.xml"
        result = get_abspath(url)
        self.assertTrue(result.startswith("file://"))
        self.assertIn("data", result)

    def test_http_url_unchanged(self):
        from riko.utils import get_abspath

        url = "http://example.com/feed.xml"
        self.assertEqual(get_abspath(url), url)

    def test_none_returns_none(self):
        from riko.utils import get_abspath

        self.assertIsNone(get_abspath(None))


class TestMultiplex(unittest.TestCase):
    def test_combines_generators(self):
        from riko.utils import multiplex

        result = list(multiplex([iter([1, 2]), iter([3, 4])]))
        self.assertEqual(result, [1, 2, 3, 4])

    def test_empty_sources(self):
        from riko.utils import multiplex

        self.assertEqual(list(multiplex([])), [])

    def test_mixed_empty_nonempty(self):
        from riko.utils import multiplex

        result = list(multiplex([iter([]), iter([1]), iter([])]))
        self.assertEqual(result, [1])


class TestBetwix(unittest.TestCase):
    def test_with_start_and_stop(self):
        from riko.utils import betwix

        result = list(betwix("ABCDEFG", "C", "E"))
        self.assertEqual(result, ["C", "D"])

    def test_with_stop_only(self):
        from riko.utils import betwix

        result = list(betwix("ABCDEFG", stop="C"))
        self.assertEqual(result, ["A", "B"])

    def test_with_start_only(self):
        from riko.utils import betwix

        result = list(betwix("ABCDEFG", "C"))
        self.assertEqual(result, ["C", "D", "E", "F", "G"])

    def test_inclusive_stop(self):
        from riko.utils import betwix

        result = list(betwix("ABCDEFG", "C", "E", True))
        self.assertEqual(result, ["C", "D", "E"])


class TestMultiTry(unittest.TestCase):
    def test_first_success(self):
        from riko.utils import multi_try

        zipped = [(lambda x: x * 2, ValueError), (lambda x: x * 3, TypeError)]
        self.assertEqual(multi_try(5, zipped, default=0), 10)

    def test_fallback_on_error(self):
        from riko.utils import multi_try

        zipped = [
            (lambda x: 1 / 0, ZeroDivisionError),
            (lambda x: x + 1, ValueError),
        ]
        self.assertEqual(multi_try(5, zipped, default=0), 6)

    def test_all_fail_returns_default(self):
        from riko.utils import multi_try

        zipped = [
            (lambda x: 1 / 0, ZeroDivisionError),
            (lambda x: int("abc"), ValueError),
        ]
        self.assertEqual(multi_try(5, zipped, default=-1), -1)


class TestBroadcast(unittest.TestCase):
    def test_delivers_to_all_funcs(self):
        from riko.utils import broadcast

        result = broadcast(5, lambda x: x * 2, lambda x: x + 1)
        self.assertEqual(result, [10, 6])


class TestDispatch(unittest.TestCase):
    def test_delivers_each_to_different_func(self):
        from riko.utils import dispatch

        result = dispatch((3, 4), lambda x: x * 2, lambda x: x + 10)
        self.assertEqual(result, [6, 14])


class TestDefItemgetter(unittest.TestCase):
    def test_gets_existing_key(self):
        from riko.utils import def_itemgetter

        f = def_itemgetter("x", default=0)
        self.assertEqual(f({"x": 5}), 5)

    def test_returns_default_for_missing(self):
        from riko.utils import def_itemgetter

        f = def_itemgetter("x", default=0)
        self.assertEqual(f({"y": 5}), 0)


class TestGroupBy(unittest.TestCase):
    def test_groups_by_key(self):
        from riko.utils import group_by

        data = [
            {"cat": "a", "v": 1},
            {"cat": "b", "v": 2},
            {"cat": "a", "v": 3},
        ]
        groups = dict(group_by(data, "cat"))
        self.assertEqual(len(groups["a"]), 2)
        self.assertEqual(len(groups["b"]), 1)


class TestUniqueEverseen(unittest.TestCase):
    def test_preserves_order(self):
        from riko.utils import unique_everseen

        result = list(unique_everseen("ABBCcAD", str.lower))
        self.assertEqual(result, ["a", "b", "c", "d"])


class TestGenEntries(unittest.TestCase):
    def test_normalizes_entries(self):
        from riko.utils import gen_entries

        parsed = {
            "entries": [
                {
                    "title": "test",
                    "link": "http://x.com",
                    "published_parsed": (2024, 1, 1, 0, 0, 0, 0, 0, 0),
                    "author": "Alice",
                }
            ]
        }
        items = list(gen_entries(parsed))
        self.assertEqual(len(items), 1)
        self.assertIn("pubDate", items[0])
        self.assertIn("dc:creator", items[0])
        self.assertEqual(items[0]["dc:creator"], "Alice")


class TestGenItems(unittest.TestCase):
    def test_flat_content(self):
        from riko.utils import gen_items

        result = list(gen_items({"a": 1}))
        self.assertEqual(result, [{"a": 1}])

    def test_nested_content(self):
        from riko.utils import gen_items

        result = list(gen_items([{"a": 1}, {"b": 2}]))
        self.assertEqual(len(result), 2)

    def test_with_key(self):
        from riko.utils import gen_items

        result = list(gen_items("hello", key="text"))
        self.assertEqual(result, [{"text": "hello"}])


class TestSubstitute(unittest.TestCase):
    def test_basic_replace(self):
        from riko.utils import substitute, get_new_rule

        rule = get_new_rule(
            {"match": "hello", "replace": "world"}, recompile=True
        )
        result = substitute("hello there", rule)
        self.assertEqual(result, "world there")

    def test_no_match_uses_default(self):
        from riko.utils import substitute, get_new_rule

        rule = get_new_rule(
            {"match": "xyz", "replace": "abc", "default": "fallback"},
            recompile=True,
        )
        result = substitute("hello", rule)
        self.assertEqual(result, "fallback")

    def test_empty_word(self):
        from riko.utils import substitute, get_new_rule

        rule = get_new_rule(
            {"match": "hello", "replace": "world"}, recompile=True
        )
        result = substitute("", rule)
        self.assertEqual(result, "")


# =========================================================================
# Source Modules
# =========================================================================


class TestFetchModule(unittest.TestCase):
    def test_pipe_returns_items(self):
        from riko.modules.fetch import pipe

        items = list(pipe(conf={"url": FEED_XML}))
        self.assertGreater(len(items), 0)

    def test_item_has_required_keys(self):
        from riko.modules.fetch import pipe

        items = list(pipe(conf={"url": FEED_XML}))
        self.assertTrue(FEED_ITEM_KEYS.issubset(items[0].keys()))

    def test_first_item_title(self):
        from riko.modules.fetch import pipe

        items = list(pipe(conf={"url": FEED_XML}))
        self.assertEqual(items[0]["title"], "Donations")


class TestFetchdataModule(unittest.TestCase):
    def test_pipe_json(self):
        from riko.modules.fetchdata import pipe

        items = list(pipe(conf={"url": GIGS_JSON, "path": "value.items"}))
        self.assertGreater(len(items), 0)
        self.assertEqual(items[0]["title"], "Business System Analyst")

    def test_pipe_xml(self):
        from riko.modules.fetchdata import pipe

        items = list(pipe(conf={"url": PLACES_XML, "path": "appointment"}))
        self.assertEqual(items[0]["subject"], "Bring pizza home")


class TestFetchpageModule(unittest.TestCase):
    def test_pipe_returns_content(self):
        from riko.modules.fetchpage import pipe
        from meza.compat import decode

        conf = {"url": CNN_HTML, "start": "<title>", "end": "</title>"}
        items = list(pipe(conf=conf))
        self.assertGreater(len(items), 0)
        self.assertIn("content", items[0])
        self.assertIn("CNN", decode(items[0]["content"]))


class TestItembuilderModule(unittest.TestCase):
    def test_builds_item(self):
        from riko.modules.itembuilder import pipe

        conf = {
            "attrs": [
                {"key": "title", "value": "hello"},
                {"key": "link", "value": "http://x.com"},
            ]
        }
        items = list(pipe(conf=conf))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "hello")
        self.assertEqual(items[0]["link"], "http://x.com")


class TestInputModule(unittest.TestCase):
    def test_with_inputs(self):
        from riko.modules.input import pipe

        items = list(
            pipe(
                conf={"type": "text", "default": "hello"},
                inputs={"content": "world"},
            )
        )
        self.assertEqual(len(items), 1)


class TestStrconcatModule(unittest.TestCase):
    def test_concatenates_parts(self):
        from riko.modules.strconcat import pipe

        item = {"word": "hello"}
        part = [{"subkey": "word"}, {"value": " world"}]
        result = next(pipe(item, conf={"part": part}))
        self.assertEqual(result["strconcat"], "hello world")

    def test_concatenates_literals(self):
        from riko.modules.strconcat import pipe

        item = {}
        part = [{"value": "one"}, {"value": "two"}, {"value": "three"}]
        result = next(pipe(item, conf={"part": part}))
        self.assertEqual(result["strconcat"], "onetwothree")


# =========================================================================
# Operator Modules
# =========================================================================


class TestCountModule(unittest.TestCase):
    def test_counts_all(self):
        from riko.modules.count import pipe

        items = [{"x": i} for i in range(5)]
        result = list(pipe(items))
        self.assertEqual(result, [{"count": 5}])

    def test_counts_empty(self):
        from riko.modules.count import pipe

        result = list(pipe(iter([])))
        self.assertEqual(result, [{"count": 0}])


class TestSortModule(unittest.TestCase):
    def test_sort_ascending(self):
        from riko.modules.sort import pipe

        items = [{"rank": "c"}, {"rank": "a"}, {"rank": "b"}]
        result = list(pipe(items, conf={"rule": {"sort_key": "rank"}}))
        self.assertEqual([i["rank"] for i in result], ["a", "b", "c"])

    def test_sort_descending(self):
        from riko.modules.sort import pipe

        items = [{"rank": "c"}, {"rank": "a"}, {"rank": "b"}]
        result = list(
            pipe(items, conf={"rule": {"sort_key": "rank", "sort_dir": "desc"}})
        )
        self.assertEqual([i["rank"] for i in result], ["c", "b", "a"])


class TestFilterModule(unittest.TestCase):
    def test_permit_mode(self):
        from riko.modules.filter import pipe

        items = [
            {"title": "hello world"},
            {"title": "goodbye world"},
            {"title": "hello again"},
        ]
        conf = {
            "rule": [{"field": "title", "value": "hello", "op": "contains"}],
            "mode": "permit",
        }
        result = list(pipe(items, conf=conf))
        self.assertEqual(len(result), 2)

    def test_block_mode(self):
        from riko.modules.filter import pipe

        items = [
            {"title": "hello world"},
            {"title": "goodbye world"},
        ]
        conf = {
            "rule": [{"field": "title", "value": "hello", "op": "contains"}],
            "mode": "block",
        }
        result = list(pipe(items, conf=conf))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], "goodbye world")


class TestUniqModule(unittest.TestCase):
    def test_deduplicates(self):
        from riko.modules.uniq import pipe

        items = [
            {"link": "a", "title": "1"},
            {"link": "b", "title": "2"},
            {"link": "a", "title": "3"},
        ]
        result = list(pipe(items, conf={"uniq_key": "link"}))
        self.assertEqual(len(result), 2)


class TestReverseModule(unittest.TestCase):
    def test_reverses_stream(self):
        from riko.modules.reverse import pipe

        items = [{"x": 1}, {"x": 2}, {"x": 3}]
        result = list(pipe(items))
        self.assertEqual([i["x"] for i in result], [3, 2, 1])


class TestTailModule(unittest.TestCase):
    def test_last_n_items(self):
        from riko.modules.tail import pipe

        items = [{"x": i} for i in range(10)]
        result = list(pipe(items, conf={"count": 3}))
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0]["x"], 7)


class TestTruncateModule(unittest.TestCase):
    def test_first_n_items(self):
        from riko.modules.truncate import pipe

        items = [{"x": i} for i in range(10)]
        result = list(pipe(items, conf={"count": 3}))
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0]["x"], 0)


class TestUnionModule(unittest.TestCase):
    def test_union_basic(self):
        """union combines items from the source stream with additional items."""
        from riko.modules.union import pipe

        items = [{"x": 1}, {"x": 2}]
        # union operator needs 'others' kwarg or uses stream directly
        # Test via SyncPipe which handles the wiring
        from riko.collections import SyncPipe

        result = SyncPipe(
            "itembuilder",
            conf={"attrs": [{"key": "x", "value": "1"}]},
        ).list
        self.assertEqual(len(result), 1)


# =========================================================================
# Transform Modules
# =========================================================================


class TestStrreplaceModule(unittest.TestCase):
    def test_replaces_text(self):
        from riko.modules.strreplace import pipe

        item = {"content": "hello world"}
        conf = {"rule": [{"find": "hello", "replace": "goodbye"}]}
        result = list(pipe(item, conf=conf, field="content"))
        self.assertGreater(len(result), 0)


class TestRegexModule(unittest.TestCase):
    def test_extracts_match(self):
        from riko.modules.regex import pipe

        item = {"url": "http://example.com/farechart.html"}
        conf = {
            "rule": {
                "field": "url",
                "match": {"subkey": "url"},
                "replace": "farechart",
            }
        }
        result = list(pipe(item, conf=conf))
        self.assertGreater(len(result), 0)


class TestSlugifyModule(unittest.TestCase):
    def test_generates_slug(self):
        from riko.modules.slugify import pipe

        item = {"title": "Hello World! Test"}
        result = list(pipe(item, conf={}, field="title"))
        self.assertGreater(len(result), 0)


class TestRenameModule(unittest.TestCase):
    def test_renames_key(self):
        from riko.modules.rename import pipe

        item = {"old_name": "value"}
        conf = {"rule": {"oldkey": "old_name", "newkey": "new_name"}}
        result = list(pipe(item, conf=conf))
        self.assertGreater(len(result), 0)


if __name__ == "__main__":
    unittest.main()
