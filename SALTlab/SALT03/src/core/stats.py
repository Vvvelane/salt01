"""分布统计的默认格式：count、mean、min、q01、q05、q25、q50、q75、q95、q99、max。"""

from __future__ import annotations

import pandas as pd

QUANTILES = {"q01": .01, "q05": .05, "q25": .25, "q50": .50, "q75": .75, "q95": .95, "q99": .99}


def dist(s) -> dict:
    s = pd.Series(s, dtype="float64").dropna()
    out = {"count": len(s), "mean": s.mean(), "min": s.min()}
    out.update({k: s.quantile(q) for k, q in QUANTILES.items()})
    out["max"] = s.max()
    return out


def dist_table(frame: pd.DataFrame, value: str, by=None) -> pd.DataFrame:
    """按 ``by`` 分组，每组一行分布；``by`` 为 None 时只有一行（全部）。"""
    if by is None:
        return pd.DataFrame([dist(frame[value])], index=["全部"])
    return pd.DataFrame({k: dist(g[value]) for k, g in frame.groupby(by, sort=True)}).T
