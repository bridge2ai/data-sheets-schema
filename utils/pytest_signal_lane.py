"""Issue 6454: whole-file signal tests with no ambient receiver threads.

Only the explicit first-scoring-signals CI lane installs these hooks. Tests
may create and join their own sender threads during the call. Linux checks
kernel tasks, including threads invisible to Python's threading registry.
"""
from collections import Counter
import os
from pathlib import Path
import sys
import threading

import pytest

SIGNAL_LANE = "first-scoring-signals"
SIGNAL_FILE = "tests/test_first_root_scope_replacement.py"


def require_single_thread(observe=None):
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("signal lane requires the main Python thread")
    if sys.platform == "linux":
        try:
            names = [entry.name for entry in Path("/proc/self/task").iterdir()]
        except OSError as exc:
            raise RuntimeError("signal lane cannot inspect Linux /proc/self/task") from exc
        if observe is not None:
            observe(len(names))
        if (not names or any(not name.isdecimal() for name in names)
                or {int(name) for name in names} != {os.getpid()} or len(names) != 1):
            raise RuntimeError("signal lane requires exactly one Linux OS task; observed " + repr(names))
    else:
        threads = threading.enumerate()
        if observe is not None:
            observe(len(threads))
        if threads != [threading.main_thread()]:
            raise RuntimeError("signal lane requires one Python thread (non-Linux check only)")


class SignalFileLane:
    def __init__(self, config):
        if os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") != "1":
            raise pytest.UsageError("signal lane requires PYTEST_DISABLE_PLUGIN_AUTOLOAD=1")
        if (any(getattr(plugin, "__name__", "").startswith("xdist.")
                for _, plugin in config.pluginmanager.list_name_plugin())
                or hasattr(config, "workerinput")
                or config.getoption("numprocesses", default=None) not in (None, 0)):
            raise pytest.UsageError("signal lane forbids xdist; use -p no:xdist")
        if (len(config.args) != 1 or "::" in config.args[0]
                or Path(config.args[0]).resolve() != (Path(config.rootpath) / SIGNAL_FILE).resolve()):
            raise pytest.UsageError("signal lane must collect only the complete " + SIGNAL_FILE)
        if (config.getoption("keyword", default="") or config.getoption("markexpr", default="")
                or config.getoption("lf", default=False) or config.getoption("stepwise", default=False)):
            raise pytest.UsageError("signal lane forbids test selectors")
        self.expected = []
        self.reports = []
        self.collection_matches = False
        self.checks = {"before": 0, "after": 0}
        self.max_threads = None

    def check_threads(self, phase):
        def observe(count):
            self.checks[phase] += 1
            self.max_threads = max(count, self.max_threads or 0)
        require_single_thread(observe)

    @staticmethod
    def description():
        suffix = ("Linux /proc/self/task checked before and after each call"
                  if sys.platform == "linux" else
                  "Python threads only; Linux OS-task guard not exercised on this host")
        return "CI signal file " + SIGNAL_FILE + ": " + suffix

    def pytest_itemcollected(self, item):
        self.expected.append(item.nodeid)

    def validate_collection(self, items):
        actual = [item.nodeid for item in items]
        if (not self.expected or actual != self.expected
                or any(node.split("::", 1)[0] != SIGNAL_FILE for node in self.expected)
                or any(count != 1 for count in Counter(self.expected).values())):
            raise pytest.UsageError("signal lane requires every collected file node exactly once, without filtering")

    @pytest.hookimpl(trylast=True)
    def pytest_collection_finish(self, session):
        self.collection_matches = [item.nodeid for item in session.items] == self.expected

    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_runtest_call(self, item):
        try:
            self.check_threads("before")
        except RuntimeError as exc:
            pytest.fail(str(exc), pytrace=False)
        outcome = yield
        # Retain an existing test failure. A passing call also has to leave no
        # surviving receiver thread for the next signal test.
        if outcome.excinfo is None:
            try:
                self.check_threads("after")
            except RuntimeError as exc:
                outcome.force_exception(pytest.fail.Exception(str(exc), pytrace=False))

    def pytest_runtest_logreport(self, report):
        self.reports.append((report.nodeid, report.when, report.outcome,
                             hasattr(report, "wasxfail")))

    def pytest_terminal_summary(self, terminalreporter):
        method = "Linux /proc/self/task" if sys.platform == "linux" else "non-Linux Python-only"
        terminalreporter.write_sep("=", "signal-lane guard evidence")
        terminalreporter.write_line(
            f"method={method}; pid={os.getpid()}; checks_before={self.checks['before']}; "
            f"checks_after={self.checks['after']}; max_threads_observed={self.max_threads}")

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session, exitstatus):
        if exitstatus != pytest.ExitCode.OK or session.exitstatus != pytest.ExitCode.OK:
            return
        required = [(node, phase, "passed", False) for node in self.expected
                    for phase in ("setup", "call", "teardown")]
        if not self.expected or not self.collection_matches or self.reports != required:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            reporter = session.config.pluginmanager.getplugin("terminalreporter")
            if reporter is not None:
                reporter.write_sep("=", "signal CI file did not pass every setup, call and teardown")
