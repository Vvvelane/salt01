"""salt-data 的只读访问：品种目录、逐合约 / 主连的 1min 与日线、主力表、涨跌停价、结算参数。

- 数据根目录沿用 SaltCore 的查找顺序（``SALT_DATA_ROOT`` → ``~/Developer/salt-data``）。
- 交易日：日历取该品种逐合约日线出现过的日期；17:00 以后的分钟归入之后第一个交易日，
  其余分钟（含跨零点的夜盘尾段）归入不早于当天的第一个交易日（与 ``sessions.trading_dates`` 同一口径）。
- 主连 1min 里成交量为 0 的行是供应商补齐的无成交分钟，``real`` 列标出真实成交的分钟。
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
from saltcore.read import data_root

SALTPAN = Path(__file__).resolve().parents[2]  # Saltpan 项目目录
ROOT = Path(data_root())
RAW = ROOT / "原始数据" / "行情数据"
DERIVED = ROOT / "派生数据"
CUTOFF = "2026-09-30"  # 研究截止交易日：近 1 年的统计窗口、保证金参考日等都以它为准；周更时改这里

_con = duckdb.connect()


def window(end: str = CUTOFF) -> tuple[str, str]:
    """近 1 年的统计窗口：截止日前 1 年（不含）到截止日，例如 2025-10-01 ～ 2026-09-30。"""
    last = pd.Timestamp(end)
    return f"{last - pd.DateOffset(years=1) + pd.Timedelta(days=1):%Y-%m-%d}", f"{last:%Y-%m-%d}"


def sql(query: str) -> pd.DataFrame:
    return _con.sql(query).df()


def split(product_id: str) -> tuple[str, str]:
    exchange, code = product_id.split(".")
    return exchange, code


def derived_dir(product_id: str) -> Path:
    """派生数据下的品种目录，例如 ``派生数据/CZCE-郑州商品交易所/AP-苹果``。"""
    exchange, code = split(product_id)
    (folder,) = DERIVED.glob(f"{exchange}-*/{code}-*")
    return folder


def _contract(code: str, column: str) -> str:
    """从文件名或代码列取出合约代码（统一大写），只认「品种代码 + 数字」。"""
    return f"upper(regexp_extract({column}, '(?i)(^|/)({code}\\d+)(\\.|$)', 2))"


def _calendar(code: str) -> str:
    return f"(select distinct cast(时间 as date) d from read_parquet('{RAW}/全部合约（日）/{code}/*.parquet'))"


def with_trading_day(source: str, code: str) -> str:
    """给带 ``ts`` 的子查询加上交易日列 ``trading_day``。"""
    key = "case when hour(ts) >= 17 then cast(ts as date) + 1 else cast(ts as date) end"
    return f"(select s.*, c.d as trading_day from (select *, {key} k from {source}) s asof join {_calendar(code)} c on s.k <= c.d)"


def contract_daily(product_id: str) -> pd.DataFrame:
    """逐合约日线：contract, trading_day, open, high, low, close, volume, amount, oi（只有成交过的日子才有行）。"""
    _, code = split(product_id)
    return sql(
        f"select * from (select {_contract(code, 'filename')} as contract, cast(时间 as date) as trading_day, 开盘价 as open, "
        f"最高价 as high, 最低价 as low, 收盘价 as close, 成交量 as volume, 成交额 as amount, 持仓量 as oi "
        f"from read_parquet('{RAW}/全部合约（日）/{code}/*.parquet', filename=true)) where contract <> ''"
    )


def minute_source(code: str) -> str:
    """逐合约 1min 的子查询；文件名解析不出「品种代码 + 数字」的（如月均价合约 L2611F）不读。"""
    return (
        f"(select * from (select {_contract(code, 'filename')} as contract, 时间 as ts, 开盘价 as open, 最高价 as high, "
        f"最低价 as low, 收盘价 as close, 成交量 as volume, 成交额 as amount, 持仓量 as oi "
        f"from read_parquet('{RAW}/全部合约/{code}[0-9]*.parquet', filename=true)) where contract <> '')"
    )


def minute_daily(product_id: str) -> pd.DataFrame:
    """逐合约 1min 按交易日合成的日线：开盘取第一根、收盘与持仓取最后一根、高低取极值、成交量与成交额求和。"""
    _, code = split(product_id)
    return sql(
        f"select contract, trading_day, arg_min(open, ts) as open, max(high) as high, min(low) as low, arg_max(close, ts) as close, "
        f"sum(volume) as volume, sum(amount) as amount, arg_max(oi, ts) as oi, count(*) as bars "
        f"from {with_trading_day(minute_source(code), code)} group by contract, trading_day"
    )


def main_source(code: str) -> str:
    """主连 1min 的子查询：contract, ts, OHLC, volume, amount, oi。"""
    return (
        f"(select upper(合约代码) as contract, 时间 as ts, 开盘价 as open, 最高价 as high, 最低价 as low, 收盘价 as close, "
        f"成交量 as volume, 成交额 as amount, 持仓量 as oi from '{RAW}/主要连续/{code}.parquet')"
    )


def main_daily(product_id: str) -> pd.DataFrame:
    """主连日线（供应商「主要连续（日）」）：trading_day, OHLC, volume, amount, oi。"""
    _, code = split(product_id)
    out = sql(
        f"select cast(时间 as date) as trading_day, 开盘价 as open, 最高价 as high, 最低价 as low, 收盘价 as close, "
        f"成交量 as volume, 成交额 as amount, 持仓量 as oi from '{RAW}/主要连续（日）/{code}.parquet'"
    )
    return out.assign(trading_day=pd.to_datetime(out["trading_day"]))


def main_minutes(product_id: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """主连 1min：contract, ts, trading_day, OHLC, volume, amount, oi, real（成交量 > 0）。"""
    _, code = split(product_id)
    out = _window(sql(f"select * exclude (k) from {with_trading_day(main_source(code), code)}"), start, end)
    return out.assign(real=out["volume"] > 0).sort_values("ts", ignore_index=True)


def _window(frame: pd.DataFrame, start: str | None, end: str | None) -> pd.DataFrame:
    day = pd.to_datetime(frame["trading_day"])
    keep = day.notna()
    if start:
        keep &= day >= pd.Timestamp(start)
    if end:
        keep &= day <= pd.Timestamp(end)
    return frame[keep].assign(trading_day=day[keep]).reset_index(drop=True)


def schedule(product_id: str) -> pd.DataFrame:
    """派生的主力合约时间表：trading_day、S（供应商主力表）、M（供应商主连）、final（最终代码）。"""
    raw = pd.read_csv(derived_dir(product_id) / "5.主力合约时间表.csv", dtype=str, encoding="utf-8-sig")
    return pd.DataFrame({
        "trading_day": pd.to_datetime(raw["时间"]), "S": raw["主力表代码S"], "M": raw["主要连续代码M"], "final": raw["最终代码"],
    })


def _per_day_table(product_id: str, name: str, columns: dict[str, str]) -> pd.DataFrame:
    raw = pd.read_csv(derived_dir(product_id) / name, encoding="utf-8-sig")
    out = raw[list(columns)].rename(columns=columns)
    out["trading_day"] = pd.to_datetime(raw["交易日期"].astype(str))
    out["contract"] = raw["合约代码"].astype(str).str.split(".").str[0].str.upper()
    return out


def limits(product_id: str) -> pd.DataFrame:
    """涨跌停价：trading_day, contract, limit_up, limit_down。"""
    return _per_day_table(product_id, "4.涨跌停价格.csv", {"涨停价": "limit_up", "跌停价": "limit_down"})


def settlement(product_id: str) -> pd.DataFrame:
    """每日结算参数：结算价、投机保证金率、手续费。源文件有整行重复（如上期能源 2026-03-24 以后），按交易日与合约去重。"""
    return _per_day_table(product_id, "6.每日结算参数.csv", {
        "结算价": "settlement", "买投机交易保证金率": "margin_rate", "交易手续费": "fee_per_lot",
        "交易手续费率": "fee_rate", "平今仓手续率": "close_today_rate",
    }).drop_duplicates(["trading_day", "contract"])
