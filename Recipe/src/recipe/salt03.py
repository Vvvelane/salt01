"""Read-only adapter from each SALT03 product's outputs to Recipe's monitor.

Recipe reads SALT03's result files and config directly; it does not import SALT03's code.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/salt03", tags=["salt03"])

SALT01 = Path(__file__).resolve().parents[3]
SALT03_ROOT = SALT01 / "SALTlab" / "SALT03"
SALT03_CONFIG = SALT03_ROOT / "config" / "afml_part1_v8.json"
SALTPAN_UNIVERSE = SALT01 / "Saltpan" / "universe_config.json"
TIMEZONE = "Asia/Shanghai"
# SALT03 csv: these instants carry a +08:00 offset; ``*_day`` columns are trading days.
TIME_COLUMNS = {"available_at", "mapping_available_at", "first_bar_start", "event_time", "entry_time", "label_start",
                "t1_vertical_bar", "t1_actual_bar"}

Phase = Literal["market", "es", "gap", "label", "es_excluded", "gap_excluded", "label_excluded"]
ES_FIELDS = ["event_id", "instrument_id", "sampling_day", "event_time", "available_at", "sample_contract", "sample_close"]
EVENT_FIELDS = [*ES_FIELDS, "entry_day", "entry_time", "entry_contract", "entry_open", "gap_ratio", "gap_status",
                "event_status", "label_status", "y", "touch", "monitor_status"]


def research_products() -> list[str]:
    """SALT03 research products (``scope.products`` in SALT03's config)."""
    return list(json.loads(SALT03_CONFIG.read_text(encoding="utf-8"))["scope"]["products"])


def active_universe() -> list[dict]:
    """Saltpan products whose status is ``active``."""
    items = json.loads(SALTPAN_UNIVERSE.read_text(encoding="utf-8"))["products"]
    return [item for item in items if item["status"] == "active"]


def _read_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    for col in frame.columns:
        if col in TIME_COLUMNS:
            frame[col] = pd.to_datetime(frame[col], utc=True).dt.tz_convert(TIMEZONE)
        elif col.endswith("_day"):
            frame[col] = pd.to_datetime(frame[col])
    return frame


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat() if value.tzinfo else value.strftime("%Y-%m-%d")
    if isinstance(value, np.bool_ | bool):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        return None if math.isnan(value) else float(value)
    return value


def uniqueness(events: pd.DataFrame) -> pd.DataFrame:
    """Concurrency and average uniqueness of accepted labels on the trading-day clock (AFML Ch.4)."""
    used = events[events["event_status"].eq("eligible") & events["label_status"].isin(["ok", "immature"])
                  & events["t1_clock"].notna()]
    if not len(used):
        return pd.DataFrame(columns=["event_id", "avg_uniqueness"])
    t0, t1 = used["start_clock"].to_numpy(dtype="float64"), used["t1_clock"].to_numpy(dtype="float64")
    grid = np.unique(np.r_[t0, t1])
    a, b = np.searchsorted(grid, t0), np.searchsorted(grid, t1)
    delta = np.zeros(len(grid), dtype="int64")
    np.add.at(delta, a, 1)
    np.add.at(delta, b, -1)
    c = np.cumsum(delta)[:-1]
    width = np.diff(grid)
    inv = np.r_[0.0, np.cumsum(np.where(c > 0, width / np.maximum(c, 1), 0.0))]
    return pd.DataFrame({"event_id": used["event_id"].to_numpy(), "avg_uniqueness": (inv[b] - inv[a]) / (t1 - t0)})


def _stamp(file: Path) -> tuple[int, int, int]:
    info = file.stat()
    return info.st_ino, info.st_mtime_ns, info.st_size


@lru_cache(maxsize=2048)
def _meta(folder: Path, module: str, sub: str | None, stamp: tuple) -> dict:
    base = folder / "outputs" / module
    return json.loads(((base / sub if sub else base) / "params.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Artifact:
    folder: Path
    module: str
    table: str
    sub: str | None = None

    @property
    def directory(self) -> Path:
        base = self.folder / "outputs" / self.module
        return base / self.sub if self.sub else base

    def stamps(self) -> tuple:
        return _stamp(self.directory / "params.json"), _stamp(self.directory / f"{self.table}.csv")

    def metadata(self) -> dict:
        return _meta(self.folder, self.module, self.sub, _stamp(self.directory / "params.json"))

    def read(self) -> pd.DataFrame:
        before = self.stamps()
        frame = _table(self, before)
        if before != self.stamps():
            raise ValueError("Artifact changed while being read")
        return frame


@lru_cache(maxsize=128)
def _table(artifact: Artifact, stamps: tuple) -> pd.DataFrame:
    frame = _read_csv(artifact.directory / f"{artifact.table}.csv")
    rows = _meta(artifact.folder, artifact.module, artifact.sub, stamps[0])["rows"][artifact.table]
    if len(frame) != rows:
        raise ValueError("Artifact row count does not match params.json")
    return frame


@dataclass(frozen=True)
class Configuration:
    es: str
    label: str
    k_l: float
    horizon: int
    k_e: float | None
    k_g: float
    b_e: float | None
    b_e_rule: str | None
    version: str
    holdout_start: str
    data_end: str

    @property
    def id(self) -> str:
        encoded = json.dumps(asdict(self), sort_keys=True, allow_nan=False).encode()
        return hashlib.sha256(encoded).hexdigest()[:20]


@dataclass(frozen=True)
class Run:
    product: str
    configuration: Configuration
    window_start: str
    created_at: str
    market: Artifact
    es: Artifact
    gap: Artifact
    label: Artifact
    event: Artifact
    stamps: tuple

    @property
    def artifacts(self) -> tuple[Artifact, ...]:
        return self.market, self.es, self.gap, self.label, self.event


def _sampling_parameters(es_name: str, params: dict) -> tuple[bool, float | None, float | None]:
    method, _, tier = es_name.rpartition("_")
    if method == "ES1_DailyClose_Fixed":
        return True, params.get("k_E_fixed", {}).get(tier), params.get("b_E", {}).get(tier)
    if method == "ES1_DailyClose_Dynamic_ATR":
        return False, params.get("k_E_ATR", {}).get(tier), None
    fixed = es_name == "ES1_DailyClose_Fixed"
    k_e = None if es_name == "ES0_DailyAll" else params.get("k_E_ATR" if es_name.endswith("_ATR") else "k_E")
    return fixed, k_e, params.get("b_E") if fixed else None


def _run(folder: Path, sub: str) -> Run:
    es_name, label_name, _ = sub.split("/")
    market, es, gap = (Artifact(folder, module, table) for module, table in
                       [("market", "daily"), ("es", "es"), ("gap", "gap")])
    label = Artifact(folder, "label", "labels", sub.split("/", 1)[1])
    event = Artifact(folder, "event", "events", sub)
    artifacts = market, es, gap, label, event
    stamps = tuple(a.stamps() for a in artifacts)
    metas = [_meta(a.folder, a.module, a.sub, stamp[0]) for a, stamp in zip(artifacts, stamps, strict=True)]
    meta = metas[-1]
    product, version, window = meta["product_id"], meta["code_version"], meta["window"]
    exchange, code = product.split(".")
    if folder.parent.name != exchange or folder.name.split("_", 1)[0] != code:
        raise ValueError("Product does not match artifact directory")
    for artifact, info in zip(artifacts, metas, strict=True):
        if (info["product_id"], info["code_version"], info["window"], info["module"], info["sub"]) != (
            product, version, window, artifact.module, artifact.sub
        ):
            raise ValueError("Artifact metadata disagrees with the selected output")
    generations = [(pd.Timestamp(info["created_at"]), stamp[0][1]) for info, stamp in zip(metas, stamps, strict=True)]
    if any(a > b for a, b in zip(generations, generations[1:])):
        raise ValueError("An upstream artifact is newer than the selected output")
    params, label_params, es_params = meta["params"], metas[3]["params"], metas[1]["params"]
    if any(params[field] != label_params[field] for field in ("label_type", "k_L", "T")) or params["label_type"] != label_name:
        raise ValueError("Label parameters disagree across outputs")
    fixed, k_e, b_e = _sampling_parameters(es_name, es_params)
    b_e_rule = es_params.get("b_E_rule") if fixed else None
    # An automatically calibrated b_E varies by product under the same rule.
    config = Configuration(es_name, label_name, float(params["k_L"]), int(params["T"]), k_e, float(params["k_G"]),
                           b_e if fixed and (not b_e_rule or b_e_rule == "notebook 指定") else None,
                           b_e_rule, version, window["holdout_start"], window["end"])
    return Run(product, config, window["start"], meta["created_at"], market, es, gap, label, event, stamps)


def _discover() -> dict[str, dict[str, Run]]:
    groups: dict[str, dict[str, Run]] = {}
    for file in sorted(SALT03_ROOT.glob("*/*/outputs/event/*/*/*/params.json")):
        try:
            run = _run(file.parents[5], "/".join(file.parts[-4:-1]))
            identifier = run.configuration.id
        except (OSError, ValueError, KeyError, TypeError):
            continue
        by_product = groups.setdefault(identifier, {})
        if run.product not in by_product or run.created_at > by_product[run.product].created_at:
            by_product[run.product] = run
    return groups


def _products() -> list[dict]:
    names = {item["product_id"]: item["name_cn"] for item in active_universe()}
    return [{"id": identifier, "name": names.get(identifier, identifier)} for identifier in research_products()]


def _configuration(run: Run) -> dict:
    return {"id": run.configuration.id, **asdict(run.configuration)}


@router.get("/catalog")
def catalog() -> dict:
    groups = _discover()
    return {"products": _products(), "configurations": [
        {**_configuration(next(iter(runs.values()))), "products": sorted(runs)} for runs in groups.values()
    ]}


def _scope(identifier: str, product: str | None) -> tuple[list[Run], list[str]]:
    groups = _discover()
    if identifier not in groups:
        raise HTTPException(404, "所选配置暂无完整产物，请刷新配置列表。")
    group = groups[identifier]
    expected = [product] if product else research_products()
    return [group[p] for p in expected if p in group], [p for p in expected if p not in group]


def _development(frame: pd.DataFrame, day: str, run: Run) -> pd.DataFrame:
    return frame[frame[day].ge(run.window_start) & frame[day].lt(run.configuration.holdout_start)]


def _holdout_cutoff(daily: pd.DataFrame, holdout_start: str) -> pd.Timestamp:
    first_bar = daily.loc[daily["trading_day"].ge(holdout_start), "first_bar_start"].min()
    calendar_cutoff = pd.Timestamp(holdout_start, tz="Asia/Shanghai")
    return calendar_cutoff if pd.isna(first_bar) else min(calendar_cutoff, first_bar)


def _sampling_outputs(run: Run) -> tuple[pd.DataFrame, pd.DataFrame]:
    es = _development(run.es.read(), "sampling_day", run)
    events = _development(run.event.read(), "sampling_day", run)
    if not events["event_id"].is_unique or not events["event_id"].isin(es["event_id"]).all():
        raise ValueError("Event output does not match its sampling input")
    return es, events


@lru_cache(maxsize=64)
def _development_data(run: Run) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    daily = run.market.read()
    es, events = _sampling_outputs(run)
    events = events.copy()
    cutoff = _holdout_cutoff(daily, run.configuration.holdout_start)
    future_entry = events["entry_day"].ge(run.configuration.holdout_start) | events["entry_time"].ge(cutoff)
    future_exit = events["t1_actual_bar"].ge(cutoff)
    events["monitor_status"] = events["event_status"]
    events.loc[future_entry, "monitor_status"] = "entry_boundary"
    passed = events["monitor_status"].eq("eligible")
    events.loc[passed, "monitor_status"] = events.loc[passed, "label_status"].fillna("label_missing")
    events.loc[passed & future_exit, "monitor_status"] = "label_boundary"
    events.loc[future_entry, ["entry_day", "entry_time", "entry_open", "entry_contract", "gap_ratio", "gap_status"]] = None
    events.loc[future_entry, "event_status"] = "entry_boundary"
    events.loc[~events["monitor_status"].eq("ok"), ["y", "touch", "ret", "t1_actual_bar", "holding_days"]] = None
    events.loc[future_entry | future_exit, "label_status"] = "holdout_boundary"
    events.loc[~_gap_pass(events), "label_status"] = None
    return _development(daily, "trading_day", run), es, events


def _read_run(run: Run) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data = _development_data(run)
    if run.stamps != tuple(a.stamps() for a in run.artifacts):
        raise ValueError("Selected outputs changed while being read")
    return data


def _gap_pass(events: pd.DataFrame) -> pd.Series:
    return events["event_status"].eq("eligible")


def _ok(events: pd.DataFrame) -> pd.Series:
    return events["monitor_status"].eq("ok")


def _provenance(run: Run) -> dict:
    return {"product": run.product, "start": run.window_start, "created_at": run.created_at,
            "output": str(run.event.directory.relative_to(SALT03_ROOT)),
            "resolved_b_e": _sampling_parameters(run.configuration.es, run.es.metadata()["params"])[2]}


@router.get("/summary")
def summary(configuration: str, product: str | None = None) -> dict:
    runs, missing = _scope(configuration, product)
    totals: Counter = Counter()
    reasons: dict[str, Counter] = {"gap": Counter(), "label": Counter()}
    touches: Counter = Counter()
    samples: list[dict] = []
    for run in runs:
        try:
            daily, es, events = _read_run(run)
            gap_pass = _gap_pass(events)
            accepted = events[_ok(events)]
            overlap = uniqueness(accepted)
            source = _provenance(run)
        except (OSError, ValueError, KeyError, TypeError):
            missing.append(run.product)
            continue
        counts = {"daily": len(daily), "market": len(es), "es": len(events), "gap": int(gap_pass.sum()), "label": len(accepted)}
        totals.update(counts)
        totals["unique_sum"] += overlap["avg_uniqueness"].sum()
        totals["unique_count"] += len(overlap)
        totals["holding"] += accepted["holding_days"].sum()
        reasons["gap"].update(events.loc[~gap_pass, "monitor_status"])
        reasons["label"].update(events.loc[gap_pass & ~_ok(events), "monitor_status"])
        touches.update(accepted["touch"].dropna())
        samples.append({**source, "counts": counts})
    if not samples:
        raise HTTPException(409, "所选范围暂时没有可读取的完整产物。")
    return {"configuration": _configuration(runs[0]), "scope": product, "start": min(r["start"] for r in samples),
            "latest_output": max(r["created_at"] for r in samples), "products": samples, "missing": sorted(missing),
            "counts": {key: totals[key] for key in ("daily", "market", "es", "gap", "label")},
            "reasons": reasons, "touches": touches,
            "dependence": {"count": totals["unique_count"],
                           "mean": totals["unique_sum"] / totals["unique_count"] if totals["unique_count"] else None,
                           "sum": totals["unique_sum"],
                           "holding": totals["holding"] / totals["label"] if totals["label"] else None}}


def _phase_rows(es: pd.DataFrame, events: pd.DataFrame, phase: Phase) -> pd.DataFrame:
    if phase in ("market", "es_excluded"):
        frame = es[ES_FIELDS]
        if phase == "es_excluded":
            frame = frame[~frame["event_id"].isin(events["event_id"])]
        return frame.assign(monitor_status="not_selected" if phase == "es_excluded" else "candidate")
    gap_pass, usable = _gap_pass(events), _ok(events)
    phase_mask = {"es": slice(None), "gap": gap_pass, "gap_excluded": ~gap_pass,
                  "label": usable, "label_excluded": gap_pass & ~usable}
    return events.loc[phase_mask[phase]].reindex(columns=EVENT_FIELDS)


def _records(frame: pd.DataFrame) -> list[dict]:
    return jsonable(frame.astype(object).where(frame.notna(), None).to_dict("records"))


@router.get("/events")
def event_list(configuration: str, phase: Phase, product: str | None = None, reason: str | None = None,
               offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=60)) -> dict:
    runs, missing = _scope(configuration, product)
    frames: list[pd.DataFrame] = []
    for run in runs:
        try:
            _, es, events = _read_run(run)
            frames.append(_phase_rows(es, events, phase))
        except (OSError, ValueError, KeyError, TypeError):
            missing.append(run.product)
    if not frames:
        raise HTTPException(409, "所选范围暂时没有可读取的完整产物。")
    rows = pd.concat(frames, ignore_index=True)
    if reason:
        rows = rows[rows["monitor_status"].eq(reason)]
    rows = rows.sort_values(["sampling_day", "event_id"], ascending=[False, True])
    return {"rows": _records(rows.iloc[offset:offset + limit]), "total": len(rows), "missing": sorted(missing)}


@router.get("/event")
def event_detail(configuration: str, product: str, event_id: str) -> dict:
    runs, _ = _scope(configuration, product)
    if not runs:
        raise HTTPException(404, "该品种暂无完整产物。")
    run = runs[0]
    try:
        daily, es, events = _read_run(run)
        selected = events[events["event_id"].eq(event_id)]
        if selected.empty:
            candidate = es.loc[es["event_id"].eq(event_id), ES_FIELDS]
            if candidate.empty:
                raise HTTPException(404, "统计窗口中没有这条事件。")
            row = _records(candidate.assign(monitor_status="not_selected"))[0]
        else:
            row = _records(selected.reindex(columns=EVENT_FIELDS + ["q", "event_H"]))[0]
        label = None
        if row["monitor_status"] == "ok":
            labels = run.label.read()
            fields = ["reference_price", "upper_barrier", "lower_barrier", "exit_reference_price", "t1_actual_bar", "touch", "y", "ret"]
            labels = labels.loc[labels["event_id"].eq(event_id)].reindex(columns=fields)
            label = _records(labels)[0] if len(labels) else None
        focus = pd.Timestamp(row["sampling_day"])
        bars = daily[(daily["trading_day"].ge(focus - pd.Timedelta(days=16))) &
                     (daily["trading_day"].le(focus + pd.Timedelta(days=24)))]
        bars = bars.dropna(subset=["open", "high", "low", "close"])
        if run.stamps != tuple(a.stamps() for a in run.artifacts):
            raise ValueError("Selected outputs changed while being read")
        return {"row": row, "label": label, "source": _provenance(run),
                "bars": _records(bars[["trading_day", "contract", "open", "high", "low", "close"]])}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(409, "事件产物正在更新或与其他阶段不一致，请刷新。") from exc


PROJECTION_AXES = ["mu_20", "sigma_20", "atr_20"]


def _projection_axes(daily: pd.DataFrame) -> pd.DataFrame:
    """Coordinates use the rolling population statistic, independently of ES/Label Q."""
    axes = daily.reindex(columns=PROJECTION_AXES).copy()
    if not {"mu_20", "sigma_20"}.issubset(daily.columns):
        close = daily["close"].where(daily["close"].gt(0))
        previous = daily["prev_close"].where(daily["prev_close"].gt(0))
        returns = np.log(close / previous).rolling(20, min_periods=20)
        if "mu_20" not in daily:
            axes["mu_20"] = returns.mean()
        if "sigma_20" not in daily:
            axes["sigma_20"] = returns.std(ddof=0)
    if "atr_20" not in daily:
        if "tr_rel" in daily:
            true_range = daily["tr_rel"]
        else:
            prev_close = daily["prev_close"].where(daily["prev_close"].gt(0))
            high, low = daily["high"], daily["low"]
            true_range = np.maximum(np.maximum(high - low, (high - prev_close).abs()), (low - prev_close).abs()) / prev_close
        axes["atr_20"] = true_range.rolling(20, min_periods=20).mean()
    return axes.replace([np.inf, -np.inf], np.nan)


@lru_cache(maxsize=56)
def _projectible_days(market: Artifact, stamp: tuple, start: str, holdout_start: str) -> pd.DataFrame:
    daily = market.read().sort_values("trading_day")
    development = daily[daily["trading_day"].lt(holdout_start)]
    if not development["trading_day"].is_unique:
        raise ValueError("Market output contains duplicate session dates")
    axes = _projection_axes(development)
    valid = development["close"].gt(0) & development["event_time"].notna() & development["trading_day"].ge(start)
    return axes.loc[valid].set_axis(pd.DatetimeIndex(development.loc[valid, "trading_day"]))


@lru_cache(maxsize=128)
def _project_run(run: Run) -> list[list]:
    es, selected = _sampling_outputs(run)
    config = run.configuration
    days = _projectible_days(run.market, run.stamps[0], run.window_start, config.holdout_start)
    labels = run.label.read()
    if not labels["event_id"].is_unique:
        raise ValueError("Label output contains duplicate event ids")
    cutoff = _holdout_cutoff(run.market.read(), config.holdout_start)
    valid_label = labels["label_status"].eq("ok") & labels["y"].isin([-1, 1]) & labels["t1_actual_bar"].lt(cutoff)
    y = labels.loc[valid_label].set_index("event_id")["y"]
    events_by_day = es.set_index("sampling_day")["event_id"].reindex(days.index)
    es0 = events_by_day.notna().to_numpy(dtype="uint8")
    current = events_by_day.isin(selected["event_id"]).to_numpy(dtype="uint8")
    outcomes = events_by_day.map(y)
    # Point flags encode ES0, current ES, +1 and −1 in the four low bits.
    flag = es0 | (current << 1) | (outcomes.eq(1).to_numpy(dtype="uint8") << 2) | (outcomes.eq(-1).to_numpy(dtype="uint8") << 3)
    if run.stamps != tuple(artifact.stamps() for artifact in run.artifacts):
        raise ValueError("Projection outputs changed while being read")
    data = days.round(10).astype(object).where(days.notna(), None)
    data["flags"] = flag
    return data.to_numpy().tolist()


@router.get("/projection")
def projection(configuration: str, product: str | None = None) -> JSONResponse:
    runs, missing = _scope(configuration, product)
    points: list[list] = []
    included = []
    for run in runs:
        try:
            points.extend(_project_run(run))
            included.append(run.product)
        except (OSError, ValueError, KeyError, TypeError):
            missing.append(run.product)
    if not included:
        raise HTTPException(409, "所选范围没有可投影的日线与事件产物。")
    return JSONResponse({"axes": PROJECTION_AXES, "configuration": _configuration(runs[0]),
                         "points": points, "products": len(included), "missing": sorted(missing)})
