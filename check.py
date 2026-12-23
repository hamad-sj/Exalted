"""Run all offline tests, including the inherited function-style tests."""
import inspect
from pathlib import Path
import runpy
import unittest
import overlay  # load real modules before any legacy headless test stubs


def suite():
    tests = unittest.TestSuite()
    for path in sorted(Path(__file__).parent.glob("tests/test_*.py")):
        module = runpy.run_path(str(path))
        for name, func in module.items():
            if name.startswith("test_") and inspect.isfunction(func):
                tests.addTest(unittest.FunctionTestCase(func, description=path.name))
    return tests


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run tests without -O.")
    raise SystemExit(not unittest.TextTestRunner(verbosity=1).run(suite()).wasSuccessful())
