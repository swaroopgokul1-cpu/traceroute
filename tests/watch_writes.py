"""Run a program and list everything it changes. Used by test_safety_scan.py.

    python tests/watch_writes.py <report file> <module> [arguments]

Python itself announces each file that is opened and each command that is started
(an "audit hook"), so nothing in the program can forget to mention one.
"""
import json
import os
import re
import runpy
import sys

WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
CHANGES = {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.truncate", "os.chmod", "os.link", "os.symlink"}
COMMANDS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile"}
# Python's own "platform" module asks for the system version this way. It changes nothing.
HARMLESS = re.compile(r"""\b(?:ver|uname -p)["']?\s*$""")

events = []


def _path(value):
    return os.path.realpath(os.fsdecode(value))


def hook(event, args):
    if event == "open" and not isinstance(args[0], int) and args[2] & WRITING:
        if os.fsdecode(args[0]).lower() != os.devnull.lower():
            events.append(["write", _path(args[0])])
    elif event in CHANGES:
        for value in args[:2] if event in ("os.rename", "os.link", "os.symlink") else args[:1]:
            if not isinstance(value, int):
                events.append([event, _path(value)])
    elif event in COMMANDS:
        command = args[1] if event == "subprocess.Popen" else args[0]
        text = command if isinstance(command, str) else " ".join(map(str, command))
        if not HARMLESS.search(text):
            events.append(["command", text])


if __name__ == "__main__":
    report, module, sys.argv = sys.argv[1], sys.argv[2], sys.argv[2:]
    sys.path[0] = os.getcwd()
    sys.addaudithook(hook)
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    finally:
        found = list(events)
        with open(report, "w", encoding="utf-8") as handle:
            json.dump(found, handle)
