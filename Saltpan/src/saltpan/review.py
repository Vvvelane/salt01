"""数据审查用的查询：在 DuckDB 里直接统计，不把分钟数据读进内存。"""

from __future__ import annotations

import pandas as pd

from .data import (
    CUTOFF,
    main_source,
    minute_daily,
    minute_source,
    schedule,
    split,
    sql,
    with_trading_day,
)

SEVERE = 0.05  # 建议起点以后，研究路径缺 1min 的交易日占比超过它算严重缺失


def path_gaps(product_id: str) -> pd.Series:
    """截止日前每个交易日，研究路径是否缺 1min：主力表最终代码为空，或那张合约当天没有 1min。SALT03 跳过这些日子。"""
    sch = schedule(product_id)
    sch = sch[sch["trading_day"] <= pd.Timestamp(CUTOFF)]
    minute = minute_daily(product_id)
    has = set(zip(pd.to_datetime(minute["trading_day"]), minute["contract"]))
    return pd.Series([(d, f) not in has for d, f in zip(sch["trading_day"], sch["final"])], index=sch["trading_day"])


def minute_checks(product_id: str) -> dict:
    """逐合约 1min 的基本完整性：非正价格、OHLC 自相矛盾、同一合约同一分钟重复。"""
    _, code = split(product_id)
    row = sql(
        f"select count(*) as n_rows, count(*) filter (where least(open, high, low, close) <= 0) as nonpositive, "
        f"count(*) filter (where high < greatest(open, close, low) or low > least(open, close, high)) as ohlc_bad, "
        f"count(*) - count(distinct (contract, ts)) as duplicated from {minute_source(code)}"
    ).iloc[0]
    return {k: int(v) for k, v in row.items()}


def main_vs_contracts(product_id: str) -> dict:
    """主连 1min 与逐合约 1min 对照（按主连当日实际跟踪的合约与时间范围）。

    - placeholder：主连里成交量为 0 的占位行；
    - main_only：主连有成交、逐合约里同一合约同一分钟没有；
    - value_diff：同一合约同一分钟两边都有，但 OHLC 或成交量不同；
    - main_missing：在主连当天跟踪该合约的 [首根, 末根] 时间范围内，逐合约有、主连没有。
    """
    _, code = split(product_id)
    row = sql(f"""
        with main_all as (select * exclude (k) from {with_trading_day(main_source(code), code)}),
        main as (select * from main_all where volume > 0),
        used as (select distinct contract from main),
        contracts as (select f.* exclude (k) from {with_trading_day(minute_source(code), code)} f where f.contract in (select contract from used)),
        span as (select contract, trading_day, min(ts) as lo, max(ts) as hi from main group by 1, 2)
        select
            (select count(*) from main_all) as n_rows,
            (select count(*) from main_all where volume = 0) as placeholder,
            (select count(*) from main m anti join contracts f on m.contract = f.contract and m.ts = f.ts) as main_only,
            (select count(*) from main m join contracts f on m.contract = f.contract and m.ts = f.ts
                where m.open <> f.open or m.high <> f.high or m.low <> f.low or m.close <> f.close or m.volume <> f.volume) as value_diff,
            (select count(*) from contracts f join span s on f.contract = s.contract and f.trading_day = s.trading_day
                and f.ts between s.lo and s.hi anti join main m on m.contract = f.contract and m.ts = f.ts) as main_missing
    """).iloc[0]
    return {k: int(v) for k, v in row.items()}
