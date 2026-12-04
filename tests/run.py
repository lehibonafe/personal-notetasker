#!/usr/bin/env python3
"""Runs the tests: python3 tests/run.py [part of a test name]"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from firefox import close_shared_page  # noqa: E402


def each_test(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from each_test(item)
        else:
            yield item


wanted = sys.argv[1] if len(sys.argv) > 1 else ""
tests = [t for t in each_test(unittest.defaultTestLoader.discover(str(HERE))) if wanted in t.id()]
if not tests:
    sys.exit(f"No test matches {wanted!r}")
try:
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
finally:
    close_shared_page()
print(f"{result.testsRun} tests, {len(result.failures)} failed, {len(result.errors)} errors")
sys.exit(not result.wasSuccessful())
