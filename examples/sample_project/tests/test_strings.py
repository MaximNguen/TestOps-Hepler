from __future__ import annotations

import pytest

from app.strings import is_palindrome, slugify, word_count


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello World", "hello-world"),
        ("  QA Automation  ", "qa-automation"),
        ("API_v2 -- Test", "api-v2-test"),
        ("", ""),
    ],
)
def test_slugify(text: str, expected: str) -> None:
    assert slugify(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A man, a plan, a canal: Panama", True),
        ("No lemon, no melon", True),
        ("Hello", False),
        ("", True),
    ],
)
def test_is_palindrome(text: str, expected: bool) -> None:
    assert is_palindrome(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("one two three", 3), ("  ", 0), ("single", 1)],
)
def test_word_count(text: str, expected: int) -> None:
    assert word_count(text) == expected
