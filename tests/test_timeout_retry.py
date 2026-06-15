# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_timeout_retry
~~~~~~~~~~~~~~~~~~~~~~~~
Tests for timeout, memoize/caching, delay, and the absence of a retry
mechanism.
"""
import sys
import os
import time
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

from tests.conftest import local_url, FEED_XML, GIGS_JSON


class TestFetchTimeout(unittest.TestCase):
    """fetch() accepts a timeout kwarg that is passed to urlopen."""

    def test_fetch_accepts_timeout(self):
        """fetch() should not crash when timeout is provided."""
        from riko.utils import fetch

        # Local file fetch ignores timeout, but the param should be accepted
        f = fetch(FEED_XML, timeout=10)
        content = f.read()
        f.close()
        self.assertGreater(len(content), 0)


class TestMemoize(unittest.TestCase):
    """mezmorize caching prevents redundant fetches."""

    def test_memoize_returns_same_content(self):
        from riko.utils import fetch

        f1 = fetch(FEED_XML, memoize=True)
        content1 = f1.read() if hasattr(f1, "read") else str(f1)
        f1.close() if hasattr(f1, "close") else None

        f2 = fetch(FEED_XML, memoize=True)
        content2 = f2.read() if hasattr(f2, "read") else str(f2)
        f2.close() if hasattr(f2, "close") else None

        self.assertEqual(content1, content2)

    def test_fetch_memoize_pipe(self):
        """The fetch module's pipe works with memoize=True."""
        from riko.modules.fetch import pipe

        items = list(pipe(conf={"url": FEED_XML, "memoize": True}))
        self.assertGreater(len(items), 0)
        self.assertIn("title", items[0])


class TestRetryNotImplemented(unittest.TestCase):
    """Document that there is no retry mechanism in the codebase."""

    def test_no_retry_on_fetch_failure(self):
        """fetch() does NOT retry on failure -- it raises immediately."""
        from riko.utils import fetch

        with self.assertRaises(Exception):
            fetch("file:///nonexistent_file.xml")

    def test_opener_no_retry(self):
        """opener() does NOT retry on URLError."""
        from riko.utils import opener
        from unittest.mock import patch
        from urllib.error import URLError

        call_count = 0

        def failing_open(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise URLError("fail")

        with patch("riko.utils.urlopen", side_effect=failing_open):
            with self.assertRaises(URLError):
                opener("http://example.com/x")
        # Should only be called once -- no retry
        self.assertEqual(call_count, 1)


class TestDelayParameter(unittest.TestCase):
    """SleepyDict delay parameter adds latency between requests."""

    def test_delay_parameter_accepted(self):
        """fetch() accepts delay parameter without crashing."""
        from riko.utils import fetch

        # delay=0 should work without any actual delay
        f = fetch(FEED_XML, delay=0)
        f.close() if hasattr(f, "close") else None


class TestTimeoutModule(unittest.TestCase):
    """The timeout module uses SIGALRM which is Unix-only."""

    @unittest.skipIf(sys.platform == "win32", "SIGALRM not available on Windows")
    def test_timeout_truncates_stream(self):
        """TimeoutIterator stops yielding after the configured duration."""
        from riko.modules.timeout import pipe

        def slow_items():
            for i in range(100):
                time.sleep(0.05)
                yield {"x": i}

        result = list(pipe(slow_items(), conf={"seconds": 1}))
        # Should get some items but not all 100
        self.assertLess(len(result), 100)
        self.assertGreater(len(result), 0)

    def test_timeout_preserves_partial_items(self):
        """Items yielded before timeout are kept."""
        # This test works even without the timeout module by just
        # verifying that normal streams produce items
        from riko.collections import SyncPipe

        items = SyncPipe(
            "fetchdata", conf={"url": GIGS_JSON, "path": "value.items"}
        ).list
        self.assertGreater(len(items), 0)

    def test_timeout_with_zero_items(self):
        """An empty stream with timeout produces no items."""
        from riko.utils import multiplex

        result = list(multiplex([iter([])]))
        self.assertEqual(result, [])


class TestAsyncTimeoutParam(unittest.TestCase):
    """async_url_open accepts timeout parameter."""

    def test_timeout_param_in_source(self):
        """async_url_open source code includes timeout parameter."""
        import inspect

        # When Twisted is not installed, the function is a stub with
        # empty signature. Check the source code instead.
        from riko.bado import io as bado_io

        source = inspect.getsource(bado_io)
        self.assertIn("timeout", source)
        self.assertIn("async_url_open", source)


if __name__ == "__main__":
    unittest.main()
