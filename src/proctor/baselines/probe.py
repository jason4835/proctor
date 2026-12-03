import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout

import pytest


class Recorder:
    def __init__(self, root, ignore):
        self.root = root
        self.ignore = ignore
        self.results = []
        self.lines = set()

    def trace(self, frame, event, _arg):
        name = frame.f_code.co_filename
        if not name.startswith(self.root):
            return None
        relative = os.path.relpath(name, self.root)
        if relative.split(os.sep)[0] in self.ignore or relative.startswith("."):
            return None
        lines = self.lines

        def local(inner, inner_event, _inner_arg):
            if inner_event == "line":
                lines.add((relative, inner.f_lineno))
            return local

        lines.add((relative, frame.f_lineno))
        return local

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        self.lines = set()
        previous = sys.gettrace()
        sys.settrace(self.trace)
        try:
            yield
        finally:
            sys.settrace(previous)
        self.results.append({"id": item.nodeid, "lines": sorted(self.lines)})

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
            self.results.append({"id": report.nodeid, "outcome": report.outcome})


def main():
    root = os.path.realpath(sys.argv[1])
    target = sys.argv[2]
    sys.path.insert(0, root)
    os.chdir(root)
    recorder = Recorder(root, {"tests", "tests_visible"})
    buffer = io.StringIO()
    with redirect_stdout(buffer), redirect_stderr(buffer):
        code = pytest.main(
            [target, "-q", "--tb=line", "-p", "no:cacheprovider"],
            plugins=[recorder],
        )
    traced = {}
    outcomes = {}
    for item in recorder.results:
        if "lines" in item:
            traced[item["id"]] = item["lines"]
        else:
            outcomes[item["id"]] = item["outcome"] == "passed"
    tests = [
        {"id": key, "passed": outcomes.get(key, False), "lines": traced.get(key, [])}
        for key in sorted(set(traced) | set(outcomes))
    ]
    print(json.dumps({"exit": int(code), "tests": tests, "tail": buffer.getvalue()[-2000:]}))


main()
