"""K 线形态列：实体、振幅、上下影线和跳空。1min、5min…60min 与 daily 通用。"""

from __future__ import annotations

from typing import overload

import numpy as np
import pandas as pd

from ..read.types import BarSet

CANDLE_COLUMNS = ["body", "body_sign", "range", "upper_shadow", "lower_shadow", "gap"]
GAP_MIN_INTERVAL = pd.Timedelta(minutes=61)  # 间隔严格大于它才算跳空
_REQUIRED = ("ts", "open", "high", "low", "close")


def _candle(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [name for name in _REQUIRED if name not in frame.columns]
    if missing:
        raise KeyError(f"缺少行情列：{missing}")

    o = frame["open"].to_numpy(dtype="float64")
    h = frame["high"].to_numpy(dtype="float64")
    l = frame["low"].to_numpy(dtype="float64")
    c = frame["close"].to_numpy(dtype="float64")
    move = c - o

    # 上一根的取法：
    # - 每个 ts 只有一行（主连、单合约）：就是序列里紧挨着的上一行，且必须与本行同一合约。
    #   主连会在合约间来回切换，不能按合约分组去找几天前同合约的那一根。
    # - 同一 ts 有多行（kind="all" 的多合约面板）：每个合约是各自独立的序列，按合约分组取上一根。
    # 合约未知（NULL）的行无法确认是否换月，gap 一律为 NaN。
    cols = ["ts", "close"]
    if "contract" not in frame.columns:
        prev = frame[cols].shift()
    elif frame["ts"].duplicated().any():
        prev = frame.groupby("contract", dropna=True, sort=False)[cols].shift()
    else:
        prev = frame[cols].shift().where(frame["contract"].eq(frame["contract"].shift()))
    # 只保留间隔 > 61 分钟的跳空（休市、隔夜、隔日）；盘内相邻 bar 之间为 NaN。
    # 盘内 bar 最多相隔 60 分钟（60min bar），真实休市至少 90 分钟，61 分钟两边都不会误判
    far = (frame["ts"] - prev["ts"]).gt(GAP_MIN_INTERVAL).to_numpy()
    gap = np.where(far, o - prev["close"].to_numpy(dtype="float64"), np.nan)

    sign = pd.array(np.sign(move), dtype="Int8")
    return frame.assign(
        body=np.abs(move),
        body_sign=sign,
        range=h - l,
        upper_shadow=h - np.maximum(o, c),
        lower_shadow=np.minimum(o, c) - l,
        gap=gap,
    )


@overload
def add_candle(bars: pd.DataFrame) -> pd.DataFrame: ...
@overload
def add_candle(bars: BarSet) -> BarSet: ...
def add_candle(bars: pd.DataFrame | BarSet) -> pd.DataFrame | BarSet:
    """返回追加了 ``CANDLE_COLUMNS`` 的新对象，不修改输入。

    - body = |C - O|，body_sign = sign(C - O) ∈ {1, 0, -1}
    - range = H - L
    - upper_shadow = H - max(O, C)，lower_shadow = min(O, C) - L
    - gap = O - 上一根 C；仅当与上一根同一（已知）合约且间隔 > 61 分钟时有值，否则 NaN；
      换月（含主连切回旧合约）后的第一根一定是 NaN
    """
    if isinstance(bars, BarSet):
        return BarSet(
            frames={key: _candle(frame) for key, frame in bars.items()},
            kind=bars.kind,
            freq=bars.freq,
        )
    return _candle(bars)
