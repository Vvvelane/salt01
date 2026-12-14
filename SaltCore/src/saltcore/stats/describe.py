"""一组数值的完整分布统计：表格 + 分布直方图与连线。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

QUANTILES = {
    "q01": 0.01,
    "q05": 0.05,
    "q10": 0.10,
    "q25": 0.25,
    "median": 0.50,
    "q75": 0.75,
    "q90": 0.90,
    "q95": 0.95,
    "q99": 0.99,
}
LADDER = ["min", "q01", "q05", "q10", "q25", "median", "q75", "q90", "q95", "q99", "max"]
STATS = ["count", "mean", *LADDER]


def _clean(values) -> np.ndarray:
    array = np.asarray(values, dtype="float64").ravel()
    return array[np.isfinite(array)]


def describe(values) -> pd.Series:
    """count、mean、min、q01…q99、max；NaN 与 ±inf 不计入。"""
    array = _clean(values)
    if array.size == 0:
        return pd.Series({name: (0 if name == "count" else np.nan) for name in STATS}, dtype="float64")
    qs = np.quantile(array, list(QUANTILES.values()))
    row = {"count": array.size, "mean": array.mean(), "min": array.min(), **dict(zip(QUANTILES, qs)), "max": array.max()}
    return pd.Series(row, dtype="float64")[STATS]


def describe_table(groups: Mapping) -> pd.DataFrame:
    """每个 group 一行；key 为 tuple 时生成 MultiIndex，如 ``("3M", "R_tick")``。"""
    rows = {key: describe(values) for key, values in groups.items()}
    table = pd.DataFrame(rows).T
    if table.empty:
        return pd.DataFrame(columns=STATS)
    if all(isinstance(key, tuple) for key in rows):
        table.index = pd.MultiIndex.from_tuples(list(rows))
    table["count"] = table["count"].astype("int64")
    return table[STATS]


DISCRETE_MAX_VALUES = 60
DISCRETE_MAX_GRID = 400
HIST_BINS = 40
TAIL = 0.005


def _hist(array: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """返回 (柱中心, 占比, 柱宽)。

    取值不超过 ``DISCRETE_MAX_VALUES`` 个时（tick 数、元/手等价格量化后的数据）按取值的公共步长铺网格，
    每格一根柱、没有样本的格占比为 0，避免分箱跨在两个 tick 之间造成空箱与锯齿；
    否则等宽分箱，箱数取 numpy 'auto' 与 ``HIST_BINS`` 的较小者。
    """
    values, counts = np.unique(np.round(array, 9), return_counts=True)
    if values.size <= DISCRETE_MAX_VALUES:
        step = np.diff(values).min() if values.size > 1 else 1.0
        grid = np.round((values - values[0]) / step).astype("int64")
        # 只有真正落在等距网格上（价格量化）才按离散画；E 这类比值取值少但不等距，仍走分箱
        if grid[-1] < DISCRETE_MAX_GRID and np.allclose(values, values[0] + grid * step):
            share = np.zeros(grid[-1] + 1)
            share[grid] = counts / array.size
            return values[0] + np.arange(grid[-1] + 1) * step, share, step * 0.8
    bins = min(HIST_BINS, len(np.histogram_bin_edges(array, bins="auto")) - 1)
    counts, edges = np.histogram(array, bins=bins)
    return (edges[:-1] + edges[1:]) / 2, counts / array.size, (edges[1] - edges[0]) * 0.9


def plot_hist_line(ax: Axes, values, *, title: str | None = None, xlabel: str | None = None) -> Axes:
    """分布直方图（纵轴为占比）+ 柱顶连线；竖虚线为 mean，竖实线为 median。

    两端极端值远超主体时（全距 > 2 倍的 0.5%–99.5% 区间），横轴只显示 0.5%–99.5% 区间并注明截去的根数；
    完整的 min / max 以 ``describe`` 表格为准。
    """
    array = _clean(values)
    if title:
        ax.set_title(title, fontsize=10)
    if xlabel:
        ax.set_xlabel(xlabel)
    if array.size == 0:
        ax.text(0.5, 0.5, "无数据", ha="center", va="center", transform=ax.transAxes)
        return ax

    stats = describe(array)
    centers, share, width = _hist(array)
    ax.bar(centers, share, width=width, color="#cfe0f3", edgecolor="#3b6ea5", linewidth=0.6)
    ax.plot(centers, share, marker="o", markersize=2.5, color="#c4572e", linewidth=1.2)
    ax.axvline(stats["mean"], color="#555555", linestyle="--", linewidth=0.9, label=f"mean {stats['mean']:.4g}")
    ax.axvline(stats["median"], color="#2b2b2b", linestyle="-", linewidth=0.9, label=f"median {stats['median']:.4g}")
    note = f"n={int(stats['count']):,}"
    # 取实际样本点（低端向上、高端向下），样本少时不会被单个极端值插值拉偏
    lo = np.quantile(array, TAIL, method="higher")
    hi = np.quantile(array, 1 - TAIL, method="lower")
    if hi > lo and stats["max"] - stats["min"] > 2 * (hi - lo):
        pad = max(width, (hi - lo) * 0.05)
        ax.set_xlim(lo - pad, hi + pad)
        cut = int(((array < lo - pad) | (array > hi + pad)).sum())
        note += f"\n显示 0.5%–99.5% 区间，截去 {cut} 根\nmin {stats['min']:.4g} / max {stats['max']:.4g}"
    ax.yaxis.set_major_formatter(lambda y, _: f"{y:.0%}")
    ax.set_ylabel("占比")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper right", fontsize=7, frameon=False)
    ax.text(0.99, 0.80, note, ha="right", va="top", fontsize=7, transform=ax.transAxes)
    return ax


def plot_grid(
    panels: Mapping[str, Mapping[str, object]],
    *,
    suptitle: str | None = None,
    panel_size: tuple[float, float] = (4.6, 3.4),
) -> Figure:
    """``panels[行][列] = values``，按行×列排成网格，每格一个 ``plot_hist_line``。"""
    import matplotlib.pyplot as plt

    rows = list(panels)
    cols = list(dict.fromkeys(col for row in panels.values() for col in row))
    fig, axes = plt.subplots(
        len(rows),
        len(cols),
        figsize=(panel_size[0] * len(cols), panel_size[1] * len(rows)),
        squeeze=False,
        constrained_layout=True,
    )
    for i, row in enumerate(rows):
        for j, col in enumerate(cols):
            ax = axes[i][j]
            if col in panels[row]:
                plot_hist_line(ax, panels[row][col], title=f"{row} · {col}")
            else:
                ax.set_axis_off()
    if suptitle:
        fig.suptitle(suptitle)
    return fig
