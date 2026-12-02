#!/usr/bin/env python3
"""Fetch official daily OHLCV series from CSIndex / SZSE / SSE / FRED and compute
auditable technical indicators for DFDN Canvas reports.

Indicators match the workspace handout (ATR与RSI股票分析讲义):
- Trend direction: MA20, MA60, ADX(14) (+DI / -DI)
- Momentum & position: Wilder RSI(14), MACD(12, 26, 9), Bollinger(20, 2)
- Volatility & risk range: Wilder ATR(14), ATR/Close (%), 2x ATR reference band
- Participation & relative strength: Volume vs MA5/MA20, 20D return vs CSI 300

Usage:
    python .cursor/skills/daily-financial-data-and-news-workflow/scripts/calc_tech_indicators.py
    python .cursor/skills/daily-financial-data-and-news-workflow/scripts/calc_tech_indicators.py --csindex 000685,931865,000300,000001 --szse 159995,399006,399001
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import math
import shutil
import subprocess
import sys
import urllib.request
from typing import Any

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}


def http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def http_get_json(url: str, timeout: int = 12) -> Any:
    return json.loads(http_get_text(url, timeout=timeout))


def fmt_date(d_str: str) -> str:
    s = d_str.strip().replace("/", "-")
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s


def trim_split_discontinuity(bars: list[dict[str, Any]], max_gap: float = 0.28) -> tuple[list[dict[str, Any]], str | None]:
    """Keep only the continuous post-split segment if an unadjusted ETF split jump exists."""
    last_break_idx = 0
    break_note = None
    for i in range(1, len(bars)):
        prev_c = bars[i - 1]["close"]
        curr_o = bars[i]["open"]
        if prev_c > 0 and curr_o > 0:
            ratio = curr_o / prev_c
            if abs(ratio - 1.0) > max_gap:
                last_break_idx = i
                break_note = f"Detected unadjusted split/re-base on {bars[i]['date']} (prev_close={prev_c}, open={curr_o}); using continuous segment from {bars[i]['date']} ({len(bars) - i} bars)."
    return bars[last_break_idx:], break_note


def fetch_csindex_bars(code: str, days: int = 200) -> dict[str, Any]:
    end_dt = dt.date.today() + dt.timedelta(days=2)
    start_dt = end_dt - dt.timedelta(days=int(days * 1.8))
    perf_url = (
        f"https://www.csindex.com.cn/csindex-home/perf/index-perf"
        f"?indexCode={code}&startDate={start_dt:%Y%m%d}&endDate={end_dt:%Y%m%d}"
    )
    payload = http_get_json(perf_url)
    rows = payload.get("data") or []
    bars: list[dict[str, Any]] = []
    name_cn = code
    for r in rows:
        name_cn = r.get("indexNameCnAll") or r.get("indexNameCn") or name_cn
        if r.get("close") is None:
            continue
        bars.append(
            {
                "date": fmt_date(str(r["tradeDate"])),
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "change_pct": float(r["changePct"]) if r.get("changePct") is not None else None,
                "volume": float(r["tradingVol"]) if r.get("tradingVol") is not None else None,
                "amount_yi": float(r["tradingValue"]) if r.get("tradingValue") is not None else None,
            }
        )
    bars.sort(key=lambda x: x["date"])

    # Merge same-day intraday / 15:00 snapshot if newer than index-perf
    quote_status = "daily_close"
    quote_time = "15:00:00"
    try:
        intra_url = f"https://www.csindex.com.cn/csindex-home/perf/index-perf-oneday?indexCode={code}"
        intra = http_get_json(intra_url).get("data") or {}
        hdr = intra.get("intraDayHeader") or {}
        pts = intra.get("intraDayPerfList") or []
        t_date = fmt_date(str(hdr.get("tradeDate") or ""))
        t_time = str(hdr.get("tradeTime") or "")
        cur_val = hdr.get("current")
        if t_date and cur_val is not None and (not bars or t_date > bars[-1]["date"]):
            high_v = float(pts[-1]["high"]) if pts and pts[-1].get("high") else float(cur_val)
            low_v = float(pts[-1]["low"]) if pts and pts[-1].get("low") else float(cur_val)
            open_v = float(hdr["openToday"]) if hdr.get("openToday") else float(cur_val)
            bars.append(
                {
                    "date": t_date,
                    "open": open_v,
                    "high": high_v,
                    "low": low_v,
                    "close": float(cur_val),
                    "change_pct": float(hdr["changePct"]) if hdr.get("changePct") is not None else None,
                    "volume": float(hdr["tradingVol"]) if hdr.get("tradingVol") is not None else None,
                    "amount_yi": float(hdr["tradingValue"]) if hdr.get("tradingValue") is not None else None,
                }
            )
            quote_time = t_time
            quote_status = "close" if t_time >= "15:00" else f"intraday_{t_time}"
    except Exception:
        pass

    return {
        "source": "中证指数有限公司 (www.csindex.com.cn)",
        "code": code,
        "name": name_cn,
        "quote_status": quote_status,
        "quote_time": quote_time,
        "bars": bars,
        "note": None,
    }


def fetch_sse_snap(code: str = "000001") -> dict[str, Any] | None:
    try:
        url = f"http://yunhq.sse.com.cn:32041/v1/sh1/snap/{code}"
        data = http_get_json(url)
        snap = data.get("snap") or []
        if len(snap) >= 10:
            d_str = fmt_date(str(data.get("date", "")))
            t_raw = f"{int(data.get('time', 0)):06d}"
            t_str = f"{t_raw[:2]}:{t_raw[2:4]}:{t_raw[4:6]}"
            return {
                "source": "上海证券交易所 (www.sse.com.cn)",
                "code": code,
                "name": snap[0],
                "date": d_str,
                "time": t_str,
                "prev_close": round(float(snap[1]), 2),
                "open": round(float(snap[2]), 2),
                "high": round(float(snap[3]), 2),
                "low": round(float(snap[4]), 2),
                "close": round(float(snap[5]), 2),
                "change": round(float(snap[6]), 2),
                "change_pct": round(float(snap[7]), 2),
                "amount_yi": round(float(snap[9]) / 1e8, 2),
            }
    except Exception:
        return None
    return None


def fetch_szse_bars(code: str) -> dict[str, Any]:
    hist_url = f"https://www.szse.cn/api/market/ssjjhq/getHistoryData?random=0.12345&cycleType=32&marketId=1&code={code}"
    payload = http_get_json(hist_url)
    data = payload.get("data") or {}
    name = data.get("name") or code
    pic = data.get("picupdata") or []
    bars: list[dict[str, Any]] = []
    # SZSE picupdata format: [date, open, close, low, high, delta, deltaPct, volume, amount]
    for row in pic:
        if len(row) < 9:
            continue
        bars.append(
            {
                "date": fmt_date(str(row[0])),
                "open": float(row[1]),
                "close": float(row[2]),
                "low": float(row[3]),
                "high": float(row[4]),
                "change_pct": float(row[6]),
                "volume": float(row[7]),
                "amount_yi": round(float(row[8]) / 1e8, 2),
            }
        )
    bars.sort(key=lambda x: x["date"])

    quote_status = "daily_close"
    quote_time = "15:00:00"
    try:
        rt_url = f"https://www.szse.cn/api/market/ssjjhq/getTimeData?random=0.23456&marketId=1&code={code}"
        rt = http_get_json(rt_url).get("data") or {}
        mkt_time = str(rt.get("marketTime") or "")
        if mkt_time:
            parts = mkt_time.split()
            t_date = fmt_date(parts[0])
            t_time = parts[1] if len(parts) > 1 else ""
            quote_time = t_time
            quote_status = "close" if t_time >= "15:00" else f"intraday_{t_time}"
            rt_bar = {
                "date": t_date,
                "open": float(rt["open"]),
                "high": float(rt["high"]),
                "low": float(rt["low"]),
                "close": float(rt["now"]),
                "change_pct": float(rt["deltaPercent"]),
                "volume": float(rt["volume"]),
                "amount_yi": round(float(rt["amount"]) / 1e8, 2),
            }
            if not bars or t_date > bars[-1]["date"]:
                bars.append(rt_bar)
            elif t_date == bars[-1]["date"]:
                bars[-1] = rt_bar
    except Exception:
        pass

    bars, note = trim_split_discontinuity(bars)
    return {
        "source": "深圳证券交易所 (www.szse.cn)",
        "code": code,
        "name": name,
        "quote_status": quote_status,
        "quote_time": quote_time,
        "bars": bars,
        "note": note,
    }


def normalize_cn_code(code: str) -> str:
    s = code.strip()
    return s.zfill(6) if s.isdigit() and len(s) < 6 else s


def fetch_fred_close_series(series_id: str = "NASDAQSOX", limit: int = 160) -> dict[str, Any]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")
    text = ""
    if curl_bin:
        proc = subprocess.run(
            [curl_bin, "-s", "-L", "--max-time", "12", url],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            text = proc.stdout.decode("utf-8", errors="replace")
    if not text:
        text = http_get_text(url, timeout=12)
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    bars: list[dict[str, Any]] = []
    prev_val: float | None = None
    for row in reader:
        if len(row) < 2 or not row[1] or row[1].strip() == ".":
            continue
        val = float(row[1])
        chg_pct = ((val / prev_val - 1.0) * 100.0) if prev_val else None
        bars.append(
            {
                "date": fmt_date(row[0]),
                "open": val,
                "high": val,
                "low": val,
                "close": val,
                "change_pct": round(chg_pct, 2) if chg_pct is not None else None,
                "volume": None,
                "amount_yi": None,
            }
        )
        prev_val = val
    bars = bars[-limit:]
    return {
        "source": f"圣路易斯联储 FRED ({series_id})",
        "code": series_id,
        "name": "费城半导体指数 (SOX)" if series_id == "NASDAQSOX" else series_id,
        "quote_status": "close",
        "quote_time": "US close",
        "bars": bars,
        "note": "FRED provides daily closing levels only (close-only indicators: MA, RSI, Bollinger, drawdown).",
    }


def sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def wilder_rsi(closes: list[float], period: int = 14) -> list[float | None]:
    n = len(closes)
    out: list[float | None] = [None] * n
    if n <= period:
        return out
    gains = []
    losses = []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    out[period] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))
    for i in range(period + 1, n):
        diff = closes[i] - closes[i - 1]
        g = max(diff, 0.0)
        l = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + l) / period
        out[i] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))
    return out


def wilder_atr(bars: list[dict[str, Any]], period: int = 14) -> list[float | None]:
    n = len(bars)
    out: list[float | None] = [None] * n
    if n <= period:
        return out
    trs: list[float] = [bars[0]["high"] - bars[0]["low"]]
    for i in range(1, n):
        h = bars[i]["high"]
        l = bars[i]["low"]
        pc = bars[i - 1]["close"]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr)
    atr = sum(trs[1 : period + 1]) / period
    out[period] = atr
    for i in range(period + 1, n):
        atr = (atr * (period - 1) + trs[i]) / period
        out[i] = atr
    return out


def wilder_adx(bars: list[dict[str, Any]], period: int = 14) -> dict[str, float | None]:
    n = len(bars)
    if n < period * 2 + 1:
        return {"adx14": None, "plus_di14": None, "minus_di14": None}
    tr_list: list[float] = []
    pdm_list: list[float] = []
    mdm_list: list[float] = []
    for i in range(1, n):
        h, l, ph, pl, pc = (
            bars[i]["high"],
            bars[i]["low"],
            bars[i - 1]["high"],
            bars[i - 1]["low"],
            bars[i - 1]["close"],
        )
        up = h - ph
        down = pl - l
        pdm = up if (up > down and up > 0) else 0.0
        mdm = down if (down > up and down > 0) else 0.0
        tr = max(h - l, abs(h - pc), abs(l - pc))
        tr_list.append(tr)
        pdm_list.append(pdm)
        mdm_list.append(mdm)

    sm_tr = sum(tr_list[:period])
    sm_pdm = sum(pdm_list[:period])
    sm_mdm = sum(mdm_list[:period])
    dx_list: list[float] = []

    def calc_dx(str_v: float, sp: float, sm: float) -> tuple[float, float, float]:
        if str_v == 0:
            return 0.0, 0.0, 0.0
        pdi = 100.0 * sp / str_v
        mdi = 100.0 * sm / str_v
        denom = pdi + mdi
        dx = 0.0 if denom == 0 else 100.0 * abs(pdi - mdi) / denom
        return pdi, mdi, dx

    pdi, mdi, dx = calc_dx(sm_tr, sm_pdm, sm_mdm)
    dx_list.append(dx)
    for i in range(period, len(tr_list)):
        sm_tr = sm_tr - (sm_tr / period) + tr_list[i]
        sm_pdm = sm_pdm - (sm_pdm / period) + pdm_list[i]
        sm_mdm = sm_mdm - (sm_mdm / period) + mdm_list[i]
        pdi, mdi, dx = calc_dx(sm_tr, sm_pdm, sm_mdm)
        dx_list.append(dx)

    adx = sum(dx_list[:period]) / period
    for i in range(period, len(dx_list)):
        adx = (adx * (period - 1) + dx_list[i]) / period
    return {
        "adx14": round(adx, 2),
        "plus_di14": round(pdi, 2),
        "minus_di14": round(mdi, 2),
    }


def ema_series(values: list[float], period: int) -> list[float]:
    k = 2.0 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def macd_calc(closes: list[float]) -> dict[str, float | str | None]:
    if len(closes) < 35:
        return {"dif": None, "dea": None, "hist": None, "hist_change": None}
    ema12 = ema_series(closes, 12)
    ema26 = ema_series(closes, 26)
    dif = [a - b for a, b in zip(ema12, ema26)]
    dea = ema_series(dif, 9)
    hist = [(d - e) * 2.0 for d, e in zip(dif, dea)]
    return {
        "dif": round(dif[-1], 4),
        "dea": round(dea[-1], 4),
        "hist": round(hist[-1], 4),
        "prev_hist": round(hist[-2], 4),
        "hist_direction": "expanding_positive"
        if hist[-1] > 0 and hist[-1] > hist[-2]
        else "shrinking_positive"
        if hist[-1] > 0
        else "narrowing_negative"
        if hist[-1] <= 0 and hist[-1] > hist[-2]
        else "expanding_negative",
    }


def bollinger(closes: list[float], period: int = 20, mult: float = 2.0) -> dict[str, float | None]:
    if len(closes) < period:
        return {"mid": None, "upper": None, "lower": None, "bandwidth_pct": None}
    window = closes[-period:]
    mid = sum(window) / period
    var = sum((x - mid) ** 2 for x in window) / period
    sd = math.sqrt(var)
    upper = mid + mult * sd
    lower = mid - mult * sd
    bw = ((upper - lower) / mid * 100.0) if mid else None
    return {
        "mid": round(mid, 4),
        "upper": round(upper, 4),
        "lower": round(lower, 4),
        "bandwidth_pct": round(bw, 2) if bw is not None else None,
    }


def summarize_asset(
    dataset: dict[str, Any],
    close_only: bool = False,
    benchmark_closes_by_date: dict[str, float] | None = None,
    tail_n: int = 20,
) -> dict[str, Any]:
    bars = dataset["bars"]
    if not bars:
        return {**dataset, "error": "no_bars"}
    closes = [b["close"] for b in bars]
    decimals = 3 if closes[-1] < 10 else 2
    r = lambda v: round(v, decimals) if v is not None else None

    ma5 = sma(closes, 5)
    ma10 = sma(closes, 10)
    ma20 = sma(closes, 20)
    ma60 = sma(closes, 60)
    rsi_seq = wilder_rsi(closes, 14)
    rsi14 = rsi_seq[-1]
    prev_rsi14 = rsi_seq[-2] if len(rsi_seq) >= 2 else None

    atr_seq = [None] * len(bars) if close_only else wilder_atr(bars, 14)
    atr14 = atr_seq[-1]
    adx_info = {"adx14": None, "plus_di14": None, "minus_di14": None} if close_only else wilder_adx(bars, 14)
    macd_info = macd_calc(closes)
    boll_info = bollinger(closes, 20, 2.0)

    last = bars[-1]
    c = last["close"]
    pct_vs = lambda m: round((c / m - 1.0) * 100.0, 2) if m else None

    # Trend classification per ATR与RSI股票分析讲义 Step 1
    if ma20 and ma60:
        if c > ma60 and ma20 > ma60:
            trend_regime = "上涨趋势 (现价与20日均线均在60日均线上方)"
        elif c < ma60 and ma20 < ma60:
            trend_regime = "下跌趋势 (现价与20日均线均在60日均线下方)"
        else:
            trend_regime = "震荡/均线交织 (现价与20日、60日均线方向未完全一致)"
    else:
        trend_regime = "样本不足60日"

    w20 = bars[-20:] if len(bars) >= 20 else bars
    high_20d = max(b["high"] for b in w20)
    low_20d = min(b["low"] for b in w20)
    high_period = max(b["high"] for b in bars)
    low_period = min(b["low"] for b in bars)
    ret_5d = round((c / closes[-6] - 1.0) * 100.0, 2) if len(closes) >= 6 else None
    ret_20d = round((c / closes[-21] - 1.0) * 100.0, 2) if len(closes) >= 21 else None

    rel_20d_vs_csi300 = None
    if benchmark_closes_by_date and len(bars) >= 21:
        d_now = bars[-1]["date"]
        d_20 = bars[-21]["date"]
        if d_now in benchmark_closes_by_date and d_20 in benchmark_closes_by_date:
            bench_ret_20d = (benchmark_closes_by_date[d_now] / benchmark_closes_by_date[d_20] - 1.0) * 100.0
            if ret_20d is not None:
                rel_20d_vs_csi300 = round(ret_20d - bench_ret_20d, 2)

    amt_vals = [b["amount_yi"] for b in bars if b.get("amount_yi") is not None]
    amt_ma5 = sma(amt_vals, 5) if amt_vals else None
    amt_ma20 = sma(amt_vals, 20) if amt_vals else None

    tail_bars = []
    for idx in range(max(0, len(bars) - tail_n), len(bars)):
        b = bars[idx]
        tail_bars.append(
            {
                "date": b["date"],
                "close": r(b["close"]),
                "change_pct": round(b["change_pct"], 2) if b.get("change_pct") is not None else None,
                "amount_yi": b.get("amount_yi"),
                "rsi14": round(rsi_seq[idx], 1) if rsi_seq[idx] is not None else None,
                "atr14": round(atr_seq[idx], decimals + 1) if atr_seq[idx] is not None else None,
            }
        )

    return {
        "source": dataset["source"],
        "code": dataset["code"],
        "name": dataset["name"],
        "latest_date": last["date"],
        "quote_status": dataset["quote_status"],
        "quote_time": dataset["quote_time"],
        "bar_count": len(bars),
        "note": dataset["note"],
        "latest": {
            "open": r(last["open"]),
            "high": r(last["high"]),
            "low": r(last["low"]),
            "close": r(c),
            "change_pct": round(last["change_pct"], 2) if last.get("change_pct") is not None else None,
            "amount_yi": last.get("amount_yi"),
            "amount_vs_ma5_pct": round((last["amount_yi"] / amt_ma5 - 1.0) * 100.0, 1)
            if last.get("amount_yi") and amt_ma5
            else None,
            "amount_vs_ma20_pct": round((last["amount_yi"] / amt_ma20 - 1.0) * 100.0, 1)
            if last.get("amount_yi") and amt_ma20
            else None,
        },
        "moving_averages": {
            "ma5": r(ma5),
            "pct_vs_ma5": pct_vs(ma5),
            "ma10": r(ma10),
            "pct_vs_ma10": pct_vs(ma10),
            "ma20": r(ma20),
            "pct_vs_ma20": pct_vs(ma20),
            "ma60": r(ma60),
            "pct_vs_ma60": pct_vs(ma60),
            "trend_regime": trend_regime,
        },
        "momentum_and_position": {
            "rsi14": round(rsi14, 2) if rsi14 is not None else None,
            "prev_rsi14": round(prev_rsi14, 2) if prev_rsi14 is not None else None,
            **adx_info,
            "macd": macd_info,
            "bollinger20": {
                "upper": r(boll_info["upper"]),
                "mid": r(boll_info["mid"]),
                "lower": r(boll_info["lower"]),
                "bandwidth_pct": boll_info["bandwidth_pct"],
            },
        },
        "volatility_and_boundaries": {
            "atr14": round(atr14, decimals + 1) if atr14 is not None else None,
            "atr_pct_of_close": round(atr14 / c * 100.0, 2) if atr14 else None,
            "two_atr": round(2.0 * atr14, decimals + 1) if atr14 is not None else None,
            "ref_band_minus_2atr": r(c - 2.0 * atr14) if atr14 is not None else None,
            "ref_band_plus_2atr": r(c + 2.0 * atr14) if atr14 is not None else None,
            "high_20d": r(high_20d),
            "low_20d": r(low_20d),
            "high_sample": r(high_period),
            "low_sample": r(low_period),
            "drawdown_from_sample_high_pct": round((c / high_period - 1.0) * 100.0, 2) if high_period else None,
        },
        "returns": {
            "ret_5d_pct": ret_5d,
            "ret_20d_pct": ret_20d,
            "rel_20d_vs_csi300_pct": rel_20d_vs_csi300,
        },
        "recent_series": tail_bars,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Fetch official market & semiconductor technical indicators.")
    parser.add_argument("--csindex", nargs="*", default=["000300,000001,000685,931865"], help="Comma/space-separated CSIndex codes")
    parser.add_argument("--szse", nargs="*", default=["159995,399006,399001"], help="Comma/space-separated SZSE codes")
    parser.add_argument("--include-sox", action="store_true", default=True, help="Include FRED NASDAQSOX")
    parser.add_argument("--tail", type=int, default=20, help="Number of recent daily bars to output")
    args = parser.parse_args()

    out: dict[str, Any] = {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sse_000001_snap": fetch_sse_snap("000001"),
        "assets": {},
    }

    cs_codes = [normalize_cn_code(x) for part in args.csindex for x in part.split(",") if x.strip()]
    sz_codes = [normalize_cn_code(x) for part in args.szse for x in part.split(",") if x.strip()]

    raw_cs: dict[str, dict[str, Any]] = {}
    for code in cs_codes:
        try:
            raw_cs[code] = fetch_csindex_bars(code)
        except Exception as exc:
            out["assets"][f"csindex:{code}"] = {"error": str(exc)}

    bench_map: dict[str, float] = {}
    if "000300" in raw_cs:
        bench_map = {b["date"]: b["close"] for b in raw_cs["000300"]["bars"]}

    for code, ds in raw_cs.items():
        out["assets"][f"csindex:{code}"] = summarize_asset(
            ds, close_only=False, benchmark_closes_by_date=bench_map, tail_n=args.tail
        )

    for code in sz_codes:
        try:
            ds = fetch_szse_bars(code)
            out["assets"][f"szse:{code}"] = summarize_asset(
                ds, close_only=False, benchmark_closes_by_date=bench_map, tail_n=args.tail
            )
        except Exception as exc:
            out["assets"][f"szse:{code}"] = {"error": str(exc)}

    if args.include_sox:
        try:
            sox_ds = fetch_fred_close_series("NASDAQSOX")
            out["assets"]["fred:NASDAQSOX"] = summarize_asset(
                sox_ds, close_only=True, benchmark_closes_by_date=None, tail_n=args.tail
            )
        except Exception as exc:
            out["assets"]["fred:NASDAQSOX"] = {"error": str(exc)}

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
