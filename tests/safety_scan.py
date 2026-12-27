"""Look for code in tools/ and agent/ that could change something.

    python -m tests.safety_scan

It reads the code without running it, and reports anything that could run commands,
write or delete files, change data with SQL, load code by name, use the network, or
read the true answers. A few places need one of these for a good reason. Each one is
listed in EXCEPTIONS with that reason, so a person can check it.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("tools", "agent")

COMMANDS = "runs commands"
FILES = "writes or deletes files"
SQL = "changes data with SQL"
LOADS = "loads or runs code by name"
NETWORK = "uses the network"
ANSWERS = "reads the true answers"

# (file, rule): why it is allowed. test_safety_scan.py also runs the agent and
# checks that the files it writes stay inside traces/ and approvals/.
EXCEPTIONS = {
    ("agent/recorder.py", FILES): "saves the run in traces/",
    ("agent/approval_stub.py", FILES): "saves the package in approvals/ until approval/ is merged",
    ("agent/tools_stub.py", SQL): "fills a pretend database in memory, only with --stub",
    ("agent/toolbox.py", LOADS): "chooses between the real tools and the stub",
    ("agent/llm_gemini.py", NETWORK): "calls the AI model",
    ("tools/demo.py", SQL): "shows that a DELETE is refused",
}

_MODULES = {
    **dict.fromkeys(("subprocess", "pty", "multiprocessing", "ctypes", "paramiko", "docker",
                     "fabric", "invoke", "pexpect"), COMMANDS),
    **dict.fromkeys(("shutil", "tempfile"), FILES),
    **dict.fromkeys(("runpy", "code", "pickle"), LOADS),
    **dict.fromkeys(("socket", "requests", "httpx", "httpx2", "aiohttp", "urllib.request", "http.client",
                     "smtplib", "ftplib", "telnetlib", "boto3"), NETWORK),
}
_OS_COMMANDS = re.compile(r"os\.(?:system|popen|startfile|kill|killpg|fork|exec\w+|spawn\w+|posix_spawn\w*)")
_OS_FILES = re.compile(r"os\.(?:remove|unlink|rename|renames|replace|rmdir|removedirs|mkdir|makedirs|chmod|"
                       r"chown|truncate|link|symlink|write)")
_CODE = {"eval", "exec", "compile", "__import__", "importlib.import_module"}
_PATH_METHODS = {"write_text", "write_bytes", "unlink", "touch", "mkdir", "rmdir", "rename", "chmod",
                 "symlink_to", "hardlink_to"}
_WRITE_MODE = re.compile(r"[wax+]")
_SQL = re.compile(
    r"\b(?:INSERT\s+INTO|DELETE\s+FROM|MERGE\s+INTO|UPDATE\s+[\w.\"]+(?:\s+AS\s+\w+)?\s+SET|"
    r"TRUNCATE\s+(?:TABLE\s+)?\w+|(?:CREATE|DROP|ALTER)\s+(?:OR\s+REPLACE\s+)?(?:TEMP\w*\s+)?"
    r"(?:TABLE|ROLE|USER|DATABASE|SCHEMA|INDEX|VIEW|FUNCTION|TRIGGER|SEQUENCE|EXTENSION)|"
    r"GRANT\s+[\w\s,]+?\s+(?:ON|TO)\b|REVOKE\s+[\w\s,]+?\s+(?:ON|FROM)\b|COPY\s+\w+\s+FROM)", re.I)
_ANSWERS = re.compile(r"ground_truth|\.runtime")


def _dotted(node, names):
    """Name a call, such as os.remove, even after "import os as o"."""
    if isinstance(node, ast.Name):
        return names.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_dotted(node.value, names)}.{node.attr}"
    return "?"


def _text(node):
    """The text of a plain string or an f-string, with x in place of each {value}."""
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "x" for part in node.values)
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _opens_for_writing(call, mode_position):
    mode = next((k.value for k in call.keywords if k.arg == "mode"), None)
    if mode is None and len(call.args) > mode_position:
        mode = call.args[mode_position]
    if mode is None:
        return False                    # the default mode only reads
    return _text(mode) is None or bool(_WRITE_MODE.search(_text(mode)))


def _check_call(call, names):
    name = _dotted(call.func, names)
    if name in _CODE:
        return LOADS
    if _OS_COMMANDS.fullmatch(name):
        return COMMANDS
    if _OS_FILES.fullmatch(name):
        return FILES
    if name in ("open", "io.open", "os.open", "codecs.open"):
        return FILES if _opens_for_writing(call, 1) else None
    if isinstance(call.func, ast.Attribute):
        method = call.func.attr
        if method in _PATH_METHODS:
            return FILES
        if method == "open":                                    # Path.open(mode)
            return FILES if _opens_for_writing(call, 0) else None
        if method == "replace" and len(call.args) == 1:         # Path.replace; text needs two
            return FILES
    return None


def scan(source, filename="example.py"):
    """Return [(line, rule, code)] for one file, without looking at EXCEPTIONS."""
    tree = ast.parse(source, filename)
    lines = source.splitlines()
    names, notes, found = {}, set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                names[item.asname or item.name.split(".")[0]] = \
                    item.name if item.asname else item.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for item in node.names:
                names[item.asname or item.name] = f"{node.module}.{item.name}"
        elif isinstance(node, ast.Expr) and _text(node.value) is not None:
            notes.add(id(node.value))   # a docstring is a note and never runs
        elif isinstance(node, ast.JoinedStr):
            notes.update(id(part) for part in node.values)      # checked as one text

    def report(node, rule):
        found.add((node.lineno, rule, lines[node.lineno - 1].strip()[:100]))

    for node in ast.walk(tree):
        imported = []
        if isinstance(node, ast.Import):
            imported = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            imported = [node.module, *(f"{node.module}.{item.name}" for item in node.names)]
            if node.module == "os":     # from os import remove
                for name in imported[1:]:
                    if _OS_COMMANDS.fullmatch(name) or _OS_FILES.fullmatch(name):
                        report(node, COMMANDS if _OS_COMMANDS.fullmatch(name) else FILES)
        for name in imported:
            rule = _MODULES.get(name) or _MODULES.get(name.split(".")[0])
            if rule:
                report(node, rule)
        if isinstance(node, ast.Call):
            rule = _check_call(node, names)
            if rule:
                report(node, rule)
        text = _text(node)
        if text is not None and id(node) not in notes:
            if _SQL.search(text):
                report(node, SQL)
            if _ANSWERS.search(text):
                report(node, ANSWERS)
    return sorted(found)


def scan_project(root=ROOT):
    """Return (problems, allowed), each a list of (file, line, rule, code)."""
    problems, allowed = [], []
    for folder in FOLDERS:
        for path in sorted((root / folder).rglob("*.py")):
            name = path.relative_to(root).as_posix()
            if "/tests/" in name:
                continue
            for line, rule, code in scan(path.read_text(encoding="utf-8"), name):
                (allowed if (name, rule) in EXCEPTIONS else problems).append((name, line, rule, code))
    return problems, allowed


def main():
    problems, allowed = scan_project()
    print("Allowed, each for a known reason:")
    for name, rule in sorted({(name, rule) for name, _, rule, _ in allowed}):
        print(f"  {name} {rule}: {EXCEPTIONS[name, rule]}")
    print("\nProblems:")
    for name, line, rule, code in problems:
        print(f"  {name} line {line} {rule}:  {code}")
    print("  none. tools/ and agent/ are read-only." if not problems else f"\n{len(problems)} found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
