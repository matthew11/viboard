"""Tests for logging configuration and best-effort error handling."""

import ast
import logging
from pathlib import Path

import pytest

from viboard.input_backends import NullInputBackend
from viboard.logging_setup import (
    DEFAULT_LOG_LEVEL,
    LOGGER_NAME,
    best_effort,
    configure_logging,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_ROOT = REPO_ROOT / "viboard"


@pytest.fixture(autouse=True)
def restore_logging():
    logger = logging.getLogger(LOGGER_NAME)
    previous_level = logger.level
    previous_handlers = list(logger.handlers)
    logger.handlers = [
        handler
        for handler in logger.handlers
        if handler.get_name() != "viboard-stderr"
    ]
    yield
    logger.handlers = previous_handlers
    logger.setLevel(previous_level)


def test_configure_logging_is_idempotent(monkeypatch):
    monkeypatch.delenv("VIBOARD_LOG_LEVEL", raising=False)

    logger = configure_logging()
    handler_count = len(logger.handlers)
    configure_logging("DEBUG")

    assert logger.name == LOGGER_NAME
    assert logger.level == logging.DEBUG
    assert len(logger.handlers) == handler_count
    assert sum(
        handler.get_name() == "viboard-stderr"
        for handler in logger.handlers
    ) == 1


def test_configure_logging_reads_environment_level(monkeypatch):
    monkeypatch.setenv("VIBOARD_LOG_LEVEL", "debug")

    assert configure_logging().level == logging.DEBUG


def test_configure_logging_falls_back_to_default_level(monkeypatch):
    monkeypatch.setenv("VIBOARD_LOG_LEVEL", "not-a-level")

    logger = configure_logging()

    assert logger.level == logging.getLevelName(DEFAULT_LOG_LEVEL)


def test_best_effort_logs_and_does_not_raise(caplog):
    logger = logging.getLogger("viboard.test-best-effort")

    with caplog.at_level(logging.DEBUG, logger="viboard.test-best-effort"):
        with best_effort("optional cleanup", logger=logger):
            raise OSError("disk full")

    assert "optional cleanup failed" in caplog.text
    assert "disk full" in caplog.text


def test_null_input_backend_warns_through_logging(caplog, capsys):
    with caplog.at_level(logging.WARNING, logger="viboard.input_backends"):
        NullInputBackend("uinput unavailable")

    assert "uinput unavailable" in caplog.text
    assert capsys.readouterr().out == ""


def test_broad_exception_handlers_stay_within_budget():
    broad_handlers = []
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ExceptHandler)
                and isinstance(node.type, ast.Name)
                and node.type.id == "Exception"
            ):
                broad_handlers.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}")

    assert len(broad_handlers) <= 96, broad_handlers


def test_production_code_has_no_print_calls_or_silent_broad_exceptions():
    print_calls = []
    silent_handlers = []
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                print_calls.append(f"{path}:{node.lineno}")
            if (
                isinstance(node, ast.ExceptHandler)
                and isinstance(node.type, ast.Name)
                and node.type.id == "Exception"
                and len(node.body) == 1
                and isinstance(node.body[0], ast.Pass)
            ):
                silent_handlers.append(f"{path}:{node.lineno}")

    assert print_calls == []
    assert silent_handlers == []
