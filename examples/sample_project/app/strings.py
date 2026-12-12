from __future__ import annotations

import re


def slugify(text: str) -> str:
    lowered = text.strip().lower()
    dashed = re.sub(r"[^a-z0-9]+", "-", lowered)
    return dashed.strip("-")


def is_palindrome(text: str) -> bool:
    cleaned = re.sub(r"[^a-z0-9]", "", text.lower())
    return cleaned == cleaned[::-1]


def word_count(text: str) -> int:
    return len(text.split())
