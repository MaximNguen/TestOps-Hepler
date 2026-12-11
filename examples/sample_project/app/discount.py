from __future__ import annotations


def apply_discount(price: float, percent: float) -> float:
    """Apply a percentage discount to a price and round to 2 decimals."""
    if price < 0:
        raise ValueError("price must be >= 0")
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)


def final_price(price: float, percent: float, tax_percent: float = 0.0) -> float:
    """Apply a discount, then add tax, rounding the result to 2 decimals."""
    if tax_percent < 0:
        raise ValueError("tax_percent must be >= 0")
    discounted = apply_discount(price, percent)
    return round(discounted * (1 + tax_percent / 100), 2)


def bulk_discount(total: float, items: int) -> float:
    """Apply a 10% bulk discount for 10 or more items."""
    if total < 0:
        raise ValueError("total must be >= 0")
    if items < 0:
        raise ValueError("items must be >= 0")
    if items >= 10:
        return round(total * 0.9, 2)
    return round(total, 2)
