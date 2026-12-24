"""ADX (+DI/-DI) computation using Wilder smoothing."""
from typing import List, Dict, Optional, Tuple


def _f(b, key):
    return float(b[key])


def compute_adx(bars: List[Dict], period: int = 14) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    """Return (plus_di, minus_di, adx) aligned with bars (same length)."""
    n = len(bars)
    plus_di: List[Optional[float]] = [None] * n
    minus_di: List[Optional[float]] = [None] * n
    adx: List[Optional[float]] = [None] * n
    if n < period * 2 + 1:
        return plus_di, minus_di, adx

    plus_dm = [0.0] * (n - 1)
    minus_dm = [0.0] * (n - 1)
    tr = [0.0] * (n - 1)
    for i in range(1, n):
        h = _f(bars[i], "high")
        l = _f(bars[i], "low")
        ph = _f(bars[i - 1], "high")
        pl = _f(bars[i - 1], "low")
        pc = _f(bars[i - 1], "close")
        up = h - ph
        down = pl - l
        plus_dm[i - 1] = up if (up > down and up > 0) else 0.0
        minus_dm[i - 1] = down if (down > up and down > 0) else 0.0
        tr[i - 1] = max(h - l, abs(h - pc), abs(l - pc))

    atr = sum(tr[:period])
    spdm = sum(plus_dm[:period])
    smdm = sum(minus_dm[:period])

    dx_list: List[float] = []
    idx = period
    pdi = 100.0 * spdm / atr if atr else 0.0
    mdi = 100.0 * smdm / atr if atr else 0.0
    plus_di[idx] = pdi
    minus_di[idx] = mdi
    dx = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) else 0.0
    dx_list.append(dx)

    for j in range(period + 1, n):
        ti = j - 1
        atr = atr - atr / period + tr[ti]
        spdm = spdm - spdm / period + plus_dm[ti]
        smdm = smdm - smdm / period + minus_dm[ti]
        pdi = 100.0 * spdm / atr if atr else 0.0
        mdi = 100.0 * smdm / atr if atr else 0.0
        plus_di[j] = pdi
        minus_di[j] = mdi
        dx = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) else 0.0
        dx_list.append(dx)

    if len(dx_list) < period:
        return plus_di, minus_di, adx

    adx_val = sum(dx_list[:period]) / period
    adx[period + period - 1] = adx_val
    for k in range(period, len(dx_list)):
        adx_val = (adx_val * (period - 1) + dx_list[k]) / period
        adx[period + k] = adx_val

    return plus_di, minus_di, adx


def detect_entry(plus_di, minus_di, adx, i, level_low=60.0, level_high=80.0):
    """Return True if bar i is a buy entry signal."""
    if i < 1:
        return False
    if plus_di[i] is None or adx[i] is None:
        return False
    if plus_di[i - 1] is None or adx[i - 1] is None:
        return False
    # uptrend: +DI above -DI
    mdi_prev = minus_di[i] if minus_di[i] is not None else 0.0
    mdi_curr = minus_di[i] if minus_di[i] is not None else 0.0
    if not (plus_di[i] > mdi_curr):
        return False
    # crossover between ADX and +DI
    prev_diff = adx[i - 1] - plus_di[i - 1]
    curr_diff = adx[i] - plus_di[i]
    crossed = (prev_diff > 0 and curr_diff <= 0) or (prev_diff < 0 and curr_diff >= 0)
    if not crossed:
        return False
    cross_level = (adx[i] + plus_di[i]) / 2.0
    if cross_level < level_low or cross_level > level_high:
        return False
    return True
