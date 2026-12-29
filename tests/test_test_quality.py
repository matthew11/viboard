"""Quality budgets for the test suite's own coupling to implementation details."""

import ast
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parent


def _test_sources():
    for path in sorted(TESTS_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        yield path, ast.parse(path.read_text(encoding="utf-8"))


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def test_private_attribute_accesses_stay_within_budget():
    private_accesses = []
    for path, tree in _test_sources():
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr.startswith("_")
                and not _is_dunder(node.attr)
            ):
                private_accesses.append(f"{path.name}:{node.lineno}")

    assert len(private_accesses) <= 300, private_accesses


def test_monkeypatch_calls_stay_within_budget():
    calls = []
    for path, tree in _test_sources():
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "monkeypatch"
            ):
                calls.append(f"{path.name}:{node.lineno}")

    assert len(calls) <= 180, calls
