"""Bounded, chronological windows over SaltCore's published history."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from saltcore import scan
from saltcore.clock import CALENDAR_FILE, NIGHT_FROM_HOUR, read_calendar, trading_day
from saltcore.read import data_root
from saltcore.read._paths import series_files
from saltcore.read._sql import build_sql
from saltcore.read.types import BarSlice

from .database import market_products
from .market_rules import rules_for
from .parameters import available_products
from .research import records
from .salt03 import active_universe

router = APIRouter(prefix="/api")


def product_info(identifier: str, available: list[dict] | None = None) -> dict:
    source = available if available is not None else market_products()
    item = next((p for p in source if p["product_id"] == identifier), None)
    if item is None:
        raise HTTPException(422, "Choose a product with published bars in salt-data")
    return {"id": identifier, "code": identifier.split(".")[1], "name": item["name"]}


def bar_slice(product: str, contract: str | None, freq: str):
    """Validate once against the Catalog and return the product with its bar source."""
    item = product_info(product)
    if not contract:
        return item, scan(product=product, freq=freq).one()
    canonical, files = series_files(product, kind="all", freq=freq)
    chosen = [path for path in files if path.stem.upper() == contract.upper()]
    if not chosen:
        raise HTTPException(422, "Contract does not belong to the selected product or has no bars")
    sql = build_sql(chosen, product_id=canonical, kind="all", freq=freq, start=None, end=None)
    return item, BarSlice(contract, canonical, sql)


@lru_cache(maxsize=4)
def _calendar(root, revision):
    return read_calendar(root)


def calendar():
    root = data_root()
    return _calendar(root, (root / CALENDAR_FILE).stat().st_mtime_ns)


def start_of_trading_day(day: pd.Timestamp) -> pd.Timestamp:
    days = calendar()
    index = int(np.searchsorted(days, day.normalize().to_datetime64()))
    previous = pd.Timestamp(days[index - 1]) if index else day - pd.Timedelta(days=1)
    return previous.normalize() + pd.Timedelta(hours=NIGHT_FROM_HOUR)


@lru_cache(maxsize=96)
def _bounds(source, revision):
    return source.query("SELECT min(ts) AS first, max(ts) AS last, count(*) AS count FROM bars").iloc[0]


def publication():
    manifest = data_root() / "元数据/manifest/current_derived.parquet"
    return manifest.stat().st_mtime_ns


def timestamp(value: str) -> str:
    try:
        parsed = pd.Timestamp(value)
        if pd.isna(parsed) or parsed.tzinfo is not None:
            raise ValueError("Use exchange-local timestamps without a timezone suffix")
        return parsed.isoformat(sep=" ")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "Invalid exchange-local timestamp") from exc


@router.get("/universe")
def universe() -> dict:
    exchanges: dict[str, list] = {}
    catalog_products = market_products(with_coverage=True)
    salt03 = {p["product_id"] for p in active_universe()}
    salt04 = available_products()
    for item in catalog_products:
        pid = item["product_id"]
        exchanges.setdefault(item["exchange"], []).append({
            "id": pid, "code": item["code"], "name": item["name"],
            "salt03": pid in salt03, "salt04": pid in salt04,
            "main_freqs": item["main_freqs"], "contract_freqs": item["contract_freqs"],
        })
    return {
        "phase": "Market",
        "source": "salt-data Catalog · v_products",
        "exchanges": [
            {"id": k, "name": k, "products": v} for k, v in exchanges.items()
        ],
    }


@router.get("/contracts")
def contracts(product: str) -> dict:
    product_info(product)
    try:
        source = scan(product=product, kind="all", freq="daily").one()
        frame = source.query(
            "SELECT contract, min(ts) AS start, max(ts) AS end FROM bars GROUP BY contract ORDER BY contract DESC"
        )
        return {"contracts": records(frame)}
    except (FileNotFoundError, ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/bars")
def bars(
    product: str,
    freq: Literal["daily", "1min"] = "daily",
    contract: str | None = None,
    anchor: str | None = None,
    before: str | None = None,
    after: str | None = None,
    limit: int = Query(default=1600, ge=100, le=5000),
) -> dict:
    if sum(v is not None for v in [anchor, before, after]) > 1:
        raise HTTPException(422, "Use one of anchor, before or after")
    try:
        item, source = bar_slice(product, contract, freq)
        bounds = _bounds(source, publication())
        if freq == "daily":
            frame = source.query("SELECT * FROM bars ORDER BY ts")
        elif anchor:
            pivot = timestamp(anchor)
            if len(anchor) == 10:
                pivot = start_of_trading_day(pd.Timestamp(pivot)).isoformat(sep=" ")
            # Include context before the selected daily bar, not just the start of a new file.
            frame = pd.concat(
                [
                    source.query(
                        f"SELECT * FROM bars WHERE ts < TIMESTAMP '{pivot}' ORDER BY ts DESC LIMIT {limit // 4}"
                    ),
                    source.query(
                        f"SELECT * FROM bars WHERE ts >= TIMESTAMP '{pivot}' ORDER BY ts LIMIT {limit * 3 // 4}"
                    ),
                ]
            ).sort_values("ts")
        else:
            where = (
                f"WHERE ts {'<' if before else '>'} TIMESTAMP '{timestamp(before or after)}'"
                if before or after
                else ""
            )
            order = "ASC" if after else "DESC"
            frame = source.query(
                f"SELECT * FROM bars {where} ORDER BY ts {order} LIMIT {limit}"
            ).sort_values("ts")
        days = trading_day(frame["ts"], calendar()) if freq == "1min" else frame["ts"]
        frame = frame.assign(trading_day=days.dt.strftime("%Y-%m-%d"))
        return {
            "product": item,
            "contract": contract,
            "freq": freq,
            "rows": records(frame),
            "row_count": int(bounds["count"]),
            "returned": len(frame),
            "first": bounds["first"].isoformat() if pd.notna(bounds["first"]) else None,
            "last": bounds["last"].isoformat() if pd.notna(bounds["last"]) else None,
            "truncated": bool(len(frame) < bounds["count"]),
            "has_before": bool(len(frame) and frame["ts"].iloc[0] > bounds["first"]),
            "has_after": bool(len(frame) and frame["ts"].iloc[-1] < bounds["last"]),
        }
    except (FileNotFoundError, KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/market/rules")
def market_rules(product: str) -> dict:
    product_info(product)
    return rules_for(product)


@router.get("/market/roll-quote")
def roll_quote(product: str, contract: str, start: str) -> dict:
    """First executable old-contract open after a main-series change."""
    _, source = bar_slice(product, contract, "1min")
    pivot = timestamp(start)
    frame = source.query(
        f"SELECT * FROM bars WHERE ts >= TIMESTAMP '{pivot}' AND volume > 0 "
        "AND low > 0 AND open BETWEEN low AND high AND close BETWEEN low AND high ORDER BY ts LIMIT 1"
    )
    if frame.empty:
        return {"bar": None}
    frame["trading_day"] = trading_day(frame["ts"], calendar()).dt.strftime("%Y-%m-%d")
    return {"bar": records(frame)[0]}


def profile_groups(groups: pd.DataFrame, tick: float) -> dict:
    """Distribute each minute's volume uniformly over price ticks, up to 64 bins."""
    if groups.empty:
        return {"bins": [], "poc": None, "minutes": 0, "volume": 0}
    lows = np.rint(groups["low"].to_numpy() / tick).astype("int64")
    highs = np.rint(groups["high"].to_numpy() / tick).astype("int64")
    volumes = groups["vol"].to_numpy(dtype=float)
    floor, ceiling = int(lows.min()), int(highs.max())
    width = max(1, (ceiling - floor + 64) // 64)
    start_bin = (lows - floor) // width
    end_bin = (highs - floor) // width
    count = int(end_bin.max()) + 1
    per_tick = volumes / (highs - lows + 1)
    same = start_bin == end_bin
    weights = np.bincount(start_bin[same], weights=volumes[same], minlength=count)
    # A wide minute contributes two partial edge bins and equally weighted interior bins.
    a, b, unit = start_bin[~same], end_bin[~same], per_tick[~same]
    np.add.at(weights, a, (floor + (a + 1) * width - lows[~same]) * unit)
    np.add.at(weights, b, (highs[~same] - floor - b * width + 1) * unit)
    delta = np.zeros(count + 1)
    np.add.at(delta, a + 1, width * unit)
    np.add.at(delta, b, -width * unit)
    weights += np.cumsum(delta[:-1])
    bins = [
        {"low": round((floor + i * width) * tick, 8),
         "high": round(min(ceiling, floor + (i + 1) * width - 1) * tick, 8),
         "volume": max(0., float(value))}
        for i, value in enumerate(weights)
    ]
    return {"bins": bins, "poc": int(weights.argmax()), "minutes": int(groups["n"].sum()),
            "volume": float(volumes.sum()), "tick": tick}


@router.get("/market/profile")
def volume_profile(product: str, start: str, end: str, freq: Literal["daily", "1min"] = "1min",
                   contract: str | None = None) -> dict:
    start, end = pd.Timestamp(timestamp(start)), pd.Timestamp(timestamp(end))
    if end < start:
        raise HTTPException(422, "Interval ends before it starts")
    if freq == "daily":
        start = start_of_trading_day(start)
        end = end.normalize() + pd.Timedelta(hours=NIGHT_FROM_HOUR) - pd.Timedelta(microseconds=1)
    try:
        _, source = bar_slice(product, contract, "1min")
        groups = source.query(
            f"SELECT low, high, sum(volume) AS vol, count(*) AS n FROM bars "
            f"WHERE ts BETWEEN TIMESTAMP '{start}' AND TIMESTAMP '{end}' "
            "AND volume > 0 AND low > 0 AND isfinite(high) AND high >= low "
            "AND open BETWEEN low AND high AND close BETWEEN low AND high GROUP BY low, high"
        )
        rules = rules_for(product)
        specs = rules["contracts"]
        relevant = [specs.get(contract, {})] if contract else specs.values()
        ticks = [s["tick"] for s in relevant if s.get("tick")]
        ticks.extend(value for value, date in rules["tick"] if value and date <= str(end.date()))
        if not ticks and not groups.empty:
            # Select a display grid from observed price precision when no spec was published.
            for digits in range(9):
                unit = 10. ** -digits
                values = groups[["low", "high"]].to_numpy() / unit
                if np.allclose(values, np.rint(values), rtol=0, atol=1e-6):
                    ticks.append(unit)
                    break
        return profile_groups(groups, min(ticks, default=1e-8))
    except (FileNotFoundError, ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
