"""Event Sampling：ES0 Daily All 与 ES1 Daily Close CUSUM。

一张表，每个 ES0 候选（有效收盘日）一行；ES1 的四个配置（Fixed、Dynamic ATR 各两档 k_E：Dense 多样本、Balanced 均衡）
是附加的状态列与事件标记，事件一定是 ES0 候选的子集。

ES0：从 Development 起点起，每个有当日收盘的交易日 D 是一个候选，方向为空（q、atr 已用此前的预热数据完成预热）。

ES1（收盘价格点累计，不除以波动率）：
    ΔP_D = C_D − C_{D−1}，两者都是当日部署合约 c_D 自身的收盘；
    S⁺ = max(0, S⁺ + ΔP)，S⁻ = min(0, S⁻ + ΔP)，M = max(S⁺, −S⁻)；M ≥ H 记事件（含等号），
    方向取主导侧（相等记 0），保存 Reset 前状态，然后双侧归零，在该收盘启动新 Cycle。
    H = P_base · a，P_base 为 Cycle 起点收盘；a = k_E · Q_D（Fixed，Q_D = q 的五年滚动中位数，``market.fixed_q``）
    或 k_E · Q^ATR_D（Dynamic ATR），都取 Cycle 起点 D 的值，周期内不变。除尺度与 k_E 外各配置机制相同。
    Dynamic STD（k_E · Q^STD_D）与 Dynamic ATR 统计结果相同，不启用。
    初始化于 Development 起点的首个收盘，初始化不产生事件。ΔP 缺失（前收盘缺失，价格链断开）时不跨缺口累计，
    在下一个可定标收盘重新初始化。动态尺度无效时等到下一个有效收盘再启动（``invalid_scale``）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.config import ES_TIERS

# 列前缀 → 配置
ES1 = {f"fixed_{t.lower()}": f"ES1_DailyClose_Fixed_{t}" for t in ES_TIERS} | {
    f"atr_{t.lower()}": f"ES1_DailyClose_Dynamic_ATR_{t}" for t in ES_TIERS}


def candidates(daily: pd.DataFrame, product_id: str, start) -> pd.DataFrame:
    """ES0 候选：``start``（Development 起点）起、q 有效、有当日收盘的交易日。``daily`` 需已含 ``q`` 与 ``event_time``。"""
    ready = daily["q"].notna() & (daily["trading_day"] >= pd.Timestamp(start))
    if not ready.any():
        return daily.iloc[0:0]
    first = daily.index[ready.to_numpy()][0]
    out = daily.loc[first:]
    out = out[out["close"] > 0].copy()
    out.insert(0, "event_id", product_id + "_" + out["trading_day"].dt.strftime("%Y%m%d"))
    out.insert(1, "instrument_id", product_id)
    return out.rename(columns={"trading_day": "sampling_day", "contract": "sample_contract", "close": "sample_close"}).reset_index(drop=True)


def cusum(close: np.ndarray, prev_close: np.ndarray, scale: np.ndarray) -> pd.DataFrame:
    """日收盘 CUSUM。``scale`` 是每日的有效相对阈值 a（Fixed 为 k_E·Q_D，Dynamic ATR 为 k_E·Q^ATR_D），在 Cycle 起点领取。

    返回每日一行：``status``（init / ok / event / restart / invalid_scale）、``event``、``direction``、``cycle_id``、
    ``s_plus``、``s_minus``（事件日为 Reset 前的值）、``h``（当日检查用的 H）、``p_base``。
    """
    n = len(close)
    out = {k: np.full(n, np.nan) for k in ("s_plus", "s_minus", "h", "p_base")}
    status = np.full(n, "", dtype=object)
    event = np.zeros(n, dtype=bool)
    direction = np.zeros(n, dtype="int64")
    cycle = np.full(n, -1, dtype="int64")

    active, sp, sn, h, base, cid = False, 0.0, 0.0, np.nan, np.nan, -1

    def start(i: int) -> bool:
        nonlocal sp, sn, h, base, cid
        if not (close[i] > 0 and scale[i] > 0):
            return False
        sp = sn = 0.0
        base, h, cid = close[i], close[i] * scale[i], cid + 1
        return True

    for i in range(n):
        dp = close[i] - prev_close[i]
        if not active or not np.isfinite(dp):
            why = "init" if cid < 0 else "restart"
            active = start(i)
            status[i] = why if active else "invalid_scale"
        else:
            sp, sn = max(0.0, sp + dp), min(0.0, sn + dp)
            m = max(sp, -sn)
            out["h"][i], out["p_base"][i], cycle[i] = h, base, cid
            out["s_plus"][i], out["s_minus"][i] = sp, sn
            if m >= h:
                event[i], status[i] = True, "event"
                direction[i] = 1 if sp > -sn else (-1 if sp < -sn else 0)
                active = start(i)
                if not active:
                    status[i] = "event_invalid_scale"
            else:
                status[i] = "ok"
            continue
        if active:
            out["h"][i], out["p_base"][i], cycle[i] = h, base, cid
            out["s_plus"][i] = out["s_minus"][i] = 0.0
    return pd.DataFrame({"status": status, "event": event, "direction": direction, "cycle_id": cycle, **out})


def es_table(daily: pd.DataFrame, product_id: str, q_ref: pd.Series, k_e_fixed: dict[str, float],
             k_e_atr: dict[str, float], start) -> pd.DataFrame:
    """ES0 候选加四个 ES1 配置的状态列（前缀见 ``ES1``）。``q_ref`` 是按交易日的 Fixed 尺度 Q_D（``market.fixed_q``），
    ``k_e_fixed``、``k_e_atr`` 按档（``ES_TIERS``）给出；``start`` 是 Development 起点，之前的预热数据不出候选。"""
    es = candidates(daily, product_id, start)
    close, prev = es["sample_close"].to_numpy(dtype="float64"), es["prev_close"].to_numpy(dtype="float64")
    atr = es["atr"].to_numpy(dtype="float64")
    q_d = q_ref.reindex(pd.DatetimeIndex(es["sampling_day"])).to_numpy(dtype="float64")
    scales = {f"fixed_{t.lower()}": float(k_e_fixed[t]) * q_d for t in ES_TIERS}
    scales |= {f"atr_{t.lower()}": float(k_e_atr[t]) * atr for t in ES_TIERS}
    parts = [es]
    for name, a in scales.items():
        state = cusum(close, prev, a)
        parts.append(state.add_prefix(f"{name}_"))
    return pd.concat(parts, axis=1)
