from __future__ import annotations

import pytest

from app.calculator import add, clamp, divide, is_even, multiply, subtract


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [(2, 3, 5), (-1, 1, 0), (0.5, 0.5, 1.0)],
)
def test_add(a: float, b: float, expected: float) -> None:
    assert add(a, b) == expected


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [(5, 3, 2), (0, 0, 0), (-2, -3, 1)],
)
def test_subtract(a: float, b: float, expected: float) -> None:
    assert subtract(a, b) == expected


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [(2, 3, 6), (-2, 3, -6), (0, 100, 0)],
)
def test_multiply(a: float, b: float, expected: float) -> None:
    assert multiply(a, b) == expected


def test_divide() -> None:
    assert divide(10, 2) == 5
    assert divide(1, 4) == 0.25


def test_divide_by_zero_raises() -> None:
    with pytest.raises(ValueError, match="division by zero"):
        divide(1, 0)


@pytest.mark.parametrize(("number", "expected"), [(2, True), (3, False), (0, True), (-4, True)])
def test_is_even(number: int, expected: bool) -> None:
    assert is_even(number) is expected


@pytest.mark.parametrize(
    ("value", "low", "high", "expected"),
    [(5, 0, 10, 5), (-5, 0, 10, 0), (15, 0, 10, 10)],
)
def test_clamp(value: float, low: float, high: float, expected: float) -> None:
    assert clamp(value, low, high) == expected


def test_clamp_invalid_range() -> None:
    with pytest.raises(ValueError, match="low must be <= high"):
        clamp(5, 10, 0)
