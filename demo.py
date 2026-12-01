"""Runnable local CLI walkthrough using direct mode and mocked model output."""
import subprocess
import sys

if __name__ == "__main__":
    raise SystemExit(subprocess.call([sys.executable, "-m", "pytest", "-s", "-q", "tests/direct/test_waiver_register.py::test_featured_ordered_walkthrough"]))
