"""Общий разбор числового ввода и проверка диапазонов для UI-калькуляторов."""

from __future__ import annotations


def parse_positive_float(raw: str, field_label: str) -> float:
    s = (raw or "").strip().replace(",", ".")
    try:
        v = float(s)
    except ValueError as exc:
        raise ValueError(
            f"{field_label}: введите число (допускаются точка или запятая как разделитель)."
        ) from exc
    if v <= 0:
        raise ValueError(f"{field_label}: нужно положительное число больше нуля.")
    return v


def require_range(name: str, value: float, lo: float, hi: float, hint: str) -> None:
    if not (lo <= value <= hi):
        raise ValueError(f"{name}: допустимо {lo:g}…{hi:g}. {hint}")
