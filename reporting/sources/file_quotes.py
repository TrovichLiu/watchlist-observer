#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CSV/JSON OHLCV quote source (open-source default)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import List

from ..cache import fixtures_dir
from ..models import Bar, Stock
from .base import SourceError


class FileQuoteSource:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or (fixtures_dir() / "quotes")

    def load_bars(self, stock: Stock) -> List[Bar]:
        csv_path = self.root / f"{stock.ticker}.csv"
        json_path = self.root / f"{stock.ticker}.json"
        if csv_path.is_file():
            return self._from_csv(csv_path)
        if json_path.is_file():
            return self._from_json(json_path)
        raise SourceError(f"No quote fixture for {stock.ticker} under {self.root}")

    def _from_csv(self, path: Path) -> List[Bar]:
        bars: List[Bar] = []
        with path.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                bars.append(
                    Bar(
                        date=str(row["date"]),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row.get("volume") or 0),
                    )
                )
        return sorted(bars, key=lambda b: b.date)

    def _from_json(self, path: Path) -> List[Bar]:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw.get("bars") if isinstance(raw, dict) else raw
        bars: List[Bar] = []
        for row in rows or []:
            bars.append(
                Bar(
                    date=str(row["date"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume") or 0),
                )
            )
        return sorted(bars, key=lambda b: b.date)
