from __future__ import annotations

from pathlib import Path

import pytest

from engine.registry import has_definition
from nodes.ai_backend import _merge_chunks
from nodes.ai_client import _extract_json
from nodes.pr import _parse_junit, _safe_target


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


def test_new_nodes_registered() -> None:
    for node_type in (
        "pr.context",
        "qa.generateTestCases",
        "qa.generateAutotests",
        "qa.runTests",
        "qa.fullReport",
    ):
        assert has_definition(node_type), node_type
