# Feature: discounts and final price calculation

## What was added

New module `app/discount.py` with three public functions:

- `apply_discount(price: float, percent: float) -> float`
  - Applies a percentage discount to `price` and rounds to 2 decimals.
  - Raises `ValueError("price must be >= 0")` when `price < 0`.
  - Raises `ValueError("percent must be between 0 and 100")` when `percent` is
    outside `[0, 100]`.

- `final_price(price: float, percent: float, tax_percent: float = 0.0) -> float`
  - First applies `apply_discount(price, percent)`, then adds `tax_percent` tax,
    and rounds the final value to 2 decimals.
  - Raises `ValueError("tax_percent must be >= 0")` when `tax_percent < 0`.
  - Inherits the validation of `apply_discount` for `price` and `percent`.

- `bulk_discount(total: float, items: int) -> float`
  - Returns `total` rounded to 2 decimals for fewer than 10 items.
  - Returns a 10% discount (`total * 0.9`, rounded to 2 decimals) for 10 or more items.
  - Raises `ValueError("total must be >= 0")` when `total < 0`.
  - Raises `ValueError("items must be >= 0")` when `items < 0`.

## Why

The checkout team needs a reusable way to calculate discounts and final prices
with tax, plus a simple bulk-discount rule for large orders. The functions are
pure and easy to test.

## Notes / edge cases

- Values are rounded with Python `round(..., 2)`.
- Boundary values `percent == 0` and `percent == 100` are valid.
- `tax_percent == 0` is valid and keeps the discounted price unchanged.
