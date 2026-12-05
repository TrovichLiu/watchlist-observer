from reporting.indicators import detect_cross, macd, sma, zigzag


def test_sma_basic():
    vals = [1.0, 2.0, 3.0, 4.0, 5.0]
    out = sma(vals, 3)
    assert out[0] is None and out[1] is None
    assert out[2] == 2.0
    assert out[4] == 4.0


def test_macd_length():
    closes = [float(i) for i in range(1, 60)]
    dif, dea, hist = macd(closes)
    assert len(dif) == len(closes) == len(dea) == len(hist)


def test_zigzag_and_cross():
    closes = [1, 2, 3, 2, 1, 2, 3, 4, 3, 2, 1, 2, 3]
    pivots = zigzag([float(x) for x in closes], step=2)
    assert pivots
    a = [None, 1.0, 2.0, 1.5, 2.5]
    b = [None, 1.5, 1.5, 2.0, 2.0]
    events = detect_cross(a, b)
    assert any(e["direction"] == "bullish" for e in events)
