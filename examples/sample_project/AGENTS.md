# AGENTS.md — testing conventions for sample_project

## Layout

- Application code lives in `app/` as small pure functions with type hints.
- Hand-written tests live in `tests/test_<module>.py`.
- Generated autotests are written to `tests/generated/`.
- Shared test setup lives in `tests/conftest.py` and `conftest.py` (adds the
  project root to `sys.path`).

## Test style (must follow)

- Use `pytest` with plain top-level functions. Do not wrap tests in classes.
- File name: `test_<module>.py`. Test name: `test_<behavior>`.
- Import production code as `from app.<module> import <function>`.
- Use `@pytest.mark.parametrize` for input/expected tables.
- Assert validation errors with `pytest.raises(ValueError, match="...")`.
- Keep one behavior per test; prefer many small tests over one big test.
- Tests must be deterministic: no network, no subprocess, no AI calls, no
  `sleep`, no real clock or random data.
- Reuse fixtures and helpers from `conftest.py`; do not duplicate `sys.path`
  setup.
- Rounding expectations use Python `round(value, 2)`.

## Example

```python
import pytest

from app.discount import apply_discount


@pytest.mark.parametrize(
    ("price", "percent", "expected"),
    [(100.0, 10, 90.0), (100.0, 0, 100.0)],
)
def test_apply_discount(price: float, percent: float, expected: float) -> None:
    assert apply_discount(price, percent) == expected


def test_apply_discount_negative_price_raises() -> None:
    with pytest.raises(ValueError, match="price must be >= 0"):
        apply_discount(-1.0, 10)
```
