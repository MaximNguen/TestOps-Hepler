from __future__ import annotations

from pathlib import Path

import pytest

from engine.registry import has_definition
from nodes.ai_backend import _merge_chunks
from nodes.ai_client import _extract_json
from nodes.pr import (
    _parse_junit,
    _project_context,
    _project_tree,
    _safe_target,
)


JUNIT = """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="suite" tests="4" failures="1" errors="1" skipped="1">
  <testcase classname="m" name="ok"/>
  <testcase classname="m" name="fail"><failure message="boom">boom</failure></testcase>
  <testcase classname="m" name="error"><error message="kaput">kaput</error></testcase>
  <testcase classname="m" name="skip"><skipped message="later"/></testcase>
</testsuite>
"""


def test_parse_junit_statuses() -> None:
    tests = {test["name"].split("::")[-1]: test for test in _parse_junit(JUNIT)}
    assert len(tests) == 4
    assert tests["ok"]["passed"] is True
    assert tests["ok"]["error"] is None
    assert tests["fail"]["passed"] is False
    assert "boom" in tests["fail"]["error"]
    assert tests["error"]["passed"] is False
    assert "kaput" in tests["error"]["error"]
    assert tests["skip"]["passed"] is False
    assert tests["skip"]["skipped"] is True


def test_safe_target_accepts_relative(tmp_path: Path) -> None:
    target = _safe_target(tmp_path, "reports/out.xml")
    assert target == (tmp_path / "reports" / "out.xml").resolve()


@pytest.mark.parametrize("relative", ["../evil.txt", "sub/../../evil.txt", ".."])
def test_safe_target_rejects_escape(tmp_path: Path, relative: str) -> None:
    with pytest.raises(ValueError):
        _safe_target(tmp_path, relative)


def test_safe_target_rejects_absolute_outside(tmp_path: Path) -> None:
    outside = (tmp_path.parent / "outside.txt").resolve()
    with pytest.raises(ValueError):
        _safe_target(tmp_path, str(outside))


def test_extract_json_variants() -> None:
    assert _extract_json('{"a": 1}') == {"a": 1}
    assert _extract_json('```json\n{"b": 2}\n```') == {"b": 2}
    assert _extract_json('prefix {"c": 3} suffix') == {"c": 3}
    assert _extract_json("prefix [1, 2] suffix") == [1, 2]


def test_merge_chunks() -> None:
    assert _merge_chunks(["abc", "abc"]) == "abc"
    assert _merge_chunks(["Hel", "Hello", "Hello world"]) == "Hello world"
    assert _merge_chunks(["a", "b", "c"]) == "a\nb\nc"


def test_project_context_reads_conventions_and_tests(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("# Conventions\nUse parametrize.\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text(
        "def test_one():\n    assert True\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "generated").mkdir()
    (tmp_path / "tests" / "generated" / "test_generated.py").write_text(
        "def test_gen():\n    assert True\n", encoding="utf-8"
    )
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")

    files = _project_context(
        tmp_path, "AGENTS.md,.env", True, max_files=20, per_file_chars=6000, total_chars=20000
    )
    by_path = {entry["path"]: entry for entry in files}
    assert "AGENTS.md" in by_path
    assert "parametrize" in by_path["AGENTS.md"]["content"]
    assert "tests/test_calc.py" in by_path
    assert "tests/generated/test_generated.py" not in by_path
    assert ".env" not in by_path


def test_project_tree_skips_generated_and_secrets(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "generated").mkdir()
    (tmp_path / "tests" / "generated" / "test_generated.py").write_text("", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")

    tree = _project_tree(tmp_path, depth=3, max_entries=200)
    assert "tests/" in tree
    assert "tests/test_calc.py" in tree
    assert "tests/generated/" not in tree
    assert ".env" not in tree


def test_new_nodes_registered() -> None:
    for node_type in (
        "pr.context",
        "qa.generateTestCases",
        "qa.generateAutotests",
        "qa.runTests",
        "qa.fullReport",
    ):
        assert has_definition(node_type), node_type
