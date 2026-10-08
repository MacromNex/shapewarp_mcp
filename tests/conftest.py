"""Pytest configuration for the legacy SHAPEwarp test scripts.

``tests/`` also contains three standalone harnesses (``run_integration_tests``,
``simple_integration_test`` and ``end_to_end_demo``) that are meant to be run
directly with ``python tests/<name>.py``. Their helper functions are named
``test_*`` and return a bool, so pytest would collect them as tests and ignore
the returned value - a failing harness would still be reported as passing.
Exclude them from collection; run them via their documented entry points.
"""

collect_ignore = [
    "run_integration_tests.py",
    "simple_integration_test.py",
    "end_to_end_demo.py",
]
