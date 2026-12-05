#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Watchlist Observer CLI（兼容投资伙伴风格入口）。

  python3 pipeline.py                 # 本地 fixtures → cache + 简报
  python3 pipeline.py local           # 同上
  python3 pipeline.py local --web     # 跑完后启动网页
"""
from __future__ import annotations

import sys

from reporting.pipeline import main

if __name__ == "__main__":
    sys.exit(main())
