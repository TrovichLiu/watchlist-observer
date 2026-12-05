#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Technical indicators for trend-reversal detection.

Algorithm ideas adapted from open-source MIT projects
(a-stock-data-quant ZigZag / MA-MACD crossover style).
Bars come from QuoteSource (default: local CSV fixtures).
"""
from __future__ import annotations

from typing import Any, List, Optional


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


def analyze_bars(
    bars: List[Any],
    *,
    ma_short: int = 5,
    ma_long: int = 20,
) -> dict[str, Any]:
    """Build technical payload from Bar-like objects (date/open/high/low/close)."""
    closes = [float(b.close) for b in bars]
    dates = [str(b.date) for b in bars]
    ma_s = sma(closes, ma_short)
    ma_l = sma(closes, ma_long)
    dif, dea, hist = macd(closes)
    zz = zigzag(closes, step=3)
    ma_crosses = detect_cross(ma_s, ma_l)
    macd_crosses = detect_cross(dif, dea)

    series: list[dict[str, Any]] = []
    for i, bar in enumerate(bars):
        series.append(
            {
                "time": dates[i],
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "volume": float(getattr(bar, "volume", 0) or 0),
                "ma_short": ma_s[i],
                "ma_long": ma_l[i],
                "macd_dif": dif[i],
                "macd_dea": dea[i],
                "macd_hist": hist[i],
            }
        )

    return {
        "ma_short_period": ma_short,
        "ma_long_period": ma_long,
        "bar_count": len(closes),
        "latest_date": dates[-1] if dates else None,
        "latest_close": closes[-1] if closes else None,
        "ma_short": ma_s[-1] if ma_s else None,
        "ma_long": ma_l[-1] if ma_l else None,
        "macd_dif": dif[-1] if dif else None,
        "macd_dea": dea[-1] if dea else None,
        "macd_hist": hist[-1] if hist else None,
        "bars": series,
        "zigzag_recent": [
            {
                "date": dates[p["index"]] if p["index"] < len(dates) else None,
                "price": p["price"],
                "type": p["type"],
            }
            for p in zz[-5:]
        ],
        "ma_cross_recent": [
            {"date": dates[e["index"]], "direction": e["direction"]}
            for e in ma_crosses[-3:]
            if e["index"] < len(dates)
        ],
        "macd_cross_recent": [
            {"date": dates[e["index"]], "direction": e["direction"]}
            for e in macd_crosses[-3:]
            if e["index"] < len(dates)
        ],
        "_ma_crosses": ma_crosses,
        "_macd_crosses": macd_crosses,
        "_zigzag": zz,
        "_dates": dates,
    }
