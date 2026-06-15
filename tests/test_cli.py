# -*- coding: utf-8 -*-
# vim: sw=4:ts=4:expandtab
"""
tests.test_cli
~~~~~~~~~~~~~~
Integration tests for the ``bin/runpipe`` CLI entry point using subprocess.
"""
import os
import sys
import subprocess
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

from tests.conftest import twisted_available

PROJECT_ROOT = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
RUNPIPE = os.path.join(PROJECT_ROOT, "bin", "runpipe")

# Wrapper code injected before runpipe to handle Windows fcntl absence
_FCNTL_SHIM = (
    "import sys, types, os; "
    "m = types.ModuleType('fcntl'); "
    "m.fcntl = lambda *a, **kw: 0; m.F_GETFL = 3; m.F_SETFL = 4; "
    "sys.modules['fcntl'] = m; "
    "os.O_NONBLOCK = getattr(os, 'O_NONBLOCK', 2048); "
)


def _run_cli(*args, timeout=60):
    """Run bin/runpipe in a subprocess and return the CompletedProcess."""
    if sys.platform == "win32":
        # On Windows we need to inject the fcntl shim before importing riko
        wrapper = (
            "%s "
            "sys.path.insert(0, r'%s'); "
            "exec(open(r'%s').read())"
        ) % (_FCNTL_SHIM, PROJECT_ROOT, RUNPIPE)
        cmd = [sys.executable, "-c", wrapper] + list(args)
    else:
        cmd = [sys.executable, RUNPIPE] + list(args)

    env = dict(os.environ)
    env["PYTHONPATH"] = PROJECT_ROOT
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=PROJECT_ROOT,
        env=env,
    )


class TestRunPipeCLI(unittest.TestCase):
    """bin/runpipe CLI integration tests."""

    def test_runpipe_demo(self):
        result = _run_cli("demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        # demo prints title and word count
        self.assertGreater(len(result.stdout.strip()), 0)

    def test_runpipe_simple1(self):
        result = _run_cli("simple1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("farechart", result.stdout)

    def test_runpipe_simple2(self):
        result = _run_cli("simple2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("google", result.stdout)

    def test_runpipe_with_test_flag(self):
        """The -t/--test flag should work without error."""
        result = _run_cli("-t", "simple1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("farechart", result.stdout)

    def test_runpipe_invalid_module(self):
        """Running a nonexistent module should fail."""
        result = _run_cli("nonexistent_module_xyz")
        self.assertNotEqual(result.returncode, 0)

    @unittest.skipIf(not twisted_available(), "Twisted not installed")
    def test_runpipe_async(self):
        """The -a flag runs the async pipe variant."""
        result = _run_cli("-a", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_runpipe_help(self):
        result = _run_cli("--help")
        # --help exits 0 and shows usage
        self.assertEqual(result.returncode, 0)
        output = result.stdout + result.stderr
        self.assertIn("runpipe", output.lower())


class TestRunPipeModuleTypes(unittest.TestCase):
    """Verify different example module types work via CLI."""

    def test_gigs(self):
        result = _run_cli("gigs")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_split(self):
        # split uses input module, needs -t flag
        result = _run_cli("-t", "split")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_wired(self):
        # wired uses input module, needs -t flag to avoid stdin prompt
        result = _run_cli("-t", "wired")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
