"""Build and execute the DuckDB query used by the market reader."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb

FIELDS = {
    "open": "开盘价",
    "high": "最高价",
    "low": "最低价",
    "close": "收盘价",
    "volume": "成交量",
    "amount": "成交额",
    "open_interest": "持仓量",
}


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect()


def _escape(value: str | Path) -> str:
    return str(value).replace("'", "''")


_FILE_CONTRACT = r"upper(regexp_extract(filename, '([^/]+)\.parquet$', 1))"
_MATCH_KEYS = ("开盘价", "最高价", "最低价", "收盘价", "成交量")


def _source(files: list[Path]) -> str:
    paths = "[" + ",".join(f"'{_escape(path)}'" for path in files) + "]"
    return f"read_parquet({paths}, union_by_name=true, filename=true)"


def _match_daily_contract(source: str, contract_files: list[Path]) -> tuple[str, str]:
    """主连日线原始文件不带合约代码：按 (时间, OHLCV) 在全合约日线里反查。

    只有恰好匹配一个合约时才填入，零个或多个匹配一律为 NULL，绝不猜。
    """
    keys = ", ".join(f'try_cast("{raw}" AS DOUBLE) AS "{raw}"' for raw in _MATCH_KEYS)
    on = " AND ".join(['m."时间" = a."时间"', *(f'try_cast(m."{raw}" AS DOUBLE) = a."{raw}"' for raw in _MATCH_KEYS)])
    group = ", ".join(['"时间"', *(f'"{raw}"' for raw in _MATCH_KEYS)])
    lookup = (
        f'SELECT {group}, CASE WHEN count(*) = 1 THEN any_value(c) END AS matched '
        f'FROM (SELECT "时间", {keys}, {_FILE_CONTRACT} AS c FROM {_source(contract_files)}) GROUP BY {group}'
    )
    joined = f"(SELECT m.*, a.matched FROM {source} AS m LEFT JOIN ({lookup}) AS a ON {on})"
    return joined, "matched"


def build_sql(
    files: list[Path],
    *,
    product_id: str,
    kind: str,
    freq: str,
    start: dt.datetime | None,
    end: dt.datetime | None,
    contract_files: list[Path] | None = None,
) -> str:
    if not files:
        raise FileNotFoundError(f"{product_id} 没有 {kind}/{freq} 行情文件")

    source = _source(files)
    if kind == "all":
        contract = _FILE_CONTRACT
    elif freq == "1min":
        contract = 'upper("合约代码")'
    elif contract_files:
        source, contract = _match_daily_contract(source, contract_files)
    else:
        contract = "NULL"

    columns = ", ".join(
        f'try_cast("{raw}" AS DOUBLE) AS {name}' for name, raw in FIELDS.items()
    )
    where = ['"时间" IS NOT NULL']
    if start is not None:
        where.append(f'cast("时间" AS TIMESTAMP) >= TIMESTAMP \'{start:%Y-%m-%d %H:%M:%S.%f}\'')
    if end is not None:
        where.append(f'cast("时间" AS TIMESTAMP) <= TIMESTAMP \'{end:%Y-%m-%d %H:%M:%S.%f}\'')

    return (
        f'SELECT cast("时间" AS TIMESTAMP) AS ts, {columns}, '
        f"cast({contract} AS VARCHAR) AS contract, '{_escape(product_id)}' AS product_id "
        f"FROM {source} WHERE {' AND '.join(where)} ORDER BY ts, contract"
    )


def resample_sql(sql: str, minutes: int, *, kind: str) -> str:
    """把 1min 查询聚合成 ``minutes`` 分钟 bar，bar 以桶起点（本盘第一分钟 + k·x 分钟）标记（与 1min 一致）。

    桶在「本盘」内切：夜盘（18:00–06:00）、日盘上午（06:00–12:00，含 10:15 小节休）、日盘下午（12:00–18:00）。
    每盘从该盘第一分钟起每 ``minutes`` 分钟一根，最后一根可以不满，绝不跨盘、跨日。
    盘的日期取 ``ts - 6h``，跨零点的夜盘尾段与当晚开盘同属一盘。
    按合约分盘，``kind="all"`` 的多合约面板互不影响；主连同一盘内出现两个合约说明数据有问题，直接报错。
    """
    session = (
        "CASE WHEN hour(ts) >= 18 OR hour(ts) < 6 THEN 0 WHEN hour(ts) < 12 THEN 1 ELSE 2 END AS sess, "
        "CAST(ts - INTERVAL 6 HOUR AS DATE) AS sday"
    )
    anchored = (
        f"SELECT *, min(ts) OVER (PARTITION BY contract, sess, sday) AS anchor, "
        f"min(contract) OVER (PARTITION BY sess, sday) <> max(contract) OVER (PARTITION BY sess, sday) AS mixed "
        f"FROM (SELECT *, {session} FROM ({sql}))"
    )
    bucket = f"anchor + to_minutes(CAST({minutes} * (date_diff('minute', anchor, ts) // {minutes}) AS BIGINT))"
    guard = (
        "CASE WHEN bool_or(mixed) THEN error('主连同一盘内出现两个合约（换月不在休市处），数据需核查：' "
        "|| strftime(min(ts), '%Y-%m-%d %H:%M')) END, "
        if kind == "main"
        else ""
    )
    return (
        f"SELECT {bucket} AS ts, arg_min(open, ts) AS open, max(high) AS high, min(low) AS low, "
        "arg_max(close, ts) AS close, sum(volume) AS volume, sum(amount) AS amount, "
        f"arg_max(open_interest, ts) AS open_interest, {guard}contract, product_id "
        f"FROM ({anchored}) GROUP BY {bucket}, contract, product_id ORDER BY ts, contract"
    )
