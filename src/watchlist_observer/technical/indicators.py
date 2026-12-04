"""Technical indicators for trend-reversal detection.

Algorithm ideas adapted from open-source MIT projects
(a-stock-data-quant ZigZag / MA-MACD crossover style). Market bars come
exclusively from ComeIn MCP `get_stock_kline`.
"""

from __future__ import annotations

from typing import Any


def sma(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if window <= 0:
        return out
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= window:
            running -= values[i - window]
        if i >= window - 1:
            out[i] = running / window
    return out


def ema(values: list[float], span: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if not values or span <= 0:
        return out
    alpha = 2 / (span + 1)
    prev: float | None = None
    for i, v in enumerate(values):
        if prev is None:
            prev = v
        else:
            prev = alpha * v + (1 - alpha) * prev
        out[i] = prev
    return out


def macd(
    closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)
    dif: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if ema_fast[i] is None or ema_slow[i] is None:
            continue
        dif[i] = ema_fast[i] - ema_slow[i]  # type: ignore[operator]
    # signal on available dif values
    dif_vals = [d if d is not None else 0.0 for d in dif]
    dea = ema(dif_vals, signal)
    hist: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if dif[i] is None or dea[i] is None:
            continue
        hist[i] = dif[i] - dea[i]  # type: ignore[operator]
    return dif, dea, hist


def zigzag(closes: list[float], step: int = 3) -> list[dict[str, Any]]:
    """Simplified ZigZag pivots (peak/trough) with local window `step`."""
    pivots: list[dict[str, Any]] = []
    n = len(closes)
    if n < step * 2 + 1:
        return pivots
    for i in range(step, n - step):
        window = closes[i - step : i + step + 1]
        center = closes[i]
        if center == max(window):
            pivots.append({"index": i, "price": center, "type": "peak"})
        elif center == min(window):
            pivots.append({"index": i, "price": center, "type": "trough"})
    # collapse consecutive same-type by keeping extremes
    cleaned: list[dict[str, Any]] = []
    for p in pivots:
        if not cleaned:
            cleaned.append(p)
            continue
        last = cleaned[-1]
        if p["type"] == last["type"]:
            if p["type"] == "peak" and p["price"] >= last["price"]:
                cleaned[-1] = p
            elif p["type"] == "trough" and p["price"] <= last["price"]:
                cleaned[-1] = p
        else:
            cleaned.append(p)
    return cleaned


def detect_cross(
    series_a: list[float | None], series_b: list[float | None]
) -> list[dict[str, Any]]:
    """Detect A crossing above/below B between consecutive defined points."""
    events: list[dict[str, Any]] = []
    prev_diff: float | None = None
    for i, (a, b) in enumerate(zip(series_a, series_b)):
        if a is None or b is None:
            continue
        diff = a - b
        if prev_diff is not None:
            if prev_diff <= 0 < diff:
                events.append({"index": i, "direction": "bullish"})
            elif prev_diff >= 0 > diff:
                events.append({"index": i, "direction": "bearish"})
        prev_diff = diff
    return events
