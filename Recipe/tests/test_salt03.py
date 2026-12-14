import json
import math
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from recipe import salt03


def write_output(folder, module, tables, params, sub=None):
    """Write one folder in SALT03's output layout: each table as csv plus params.json."""
    path = folder / "outputs" / module
    path = path / sub if sub else path
    path.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(path / f"{name}.csv", index=False, encoding="utf-8-sig")
    meta = {"module": module, "sub": sub, **params, "rows": {k: len(v) for k, v in tables.items()},
            "code_version": "test", "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    (path / "params.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


class Salt03MonitorTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        guard = patch.object(salt03, "SALT03_ROOT", self.root)
        guard.start()
        self.addCleanup(guard.stop)

    def _write_run(self, code, k_l, version="ES1_DailyClose_Fixed", *, projection=False):
        identifier = f"DCE.{code}"
        folder = self.root / "DCE" / code
        dates = ["2025-09-28", "2025-09-29", "2025-09-30", "2025-10-01"]
        window = {"start": dates[0], "holdout_start": dates[3], "end": "2025-10-07"}
        metadata = {"product_id": identifier, "window": window}
        ts = [f"{date} 15:00:00+08:00" for date in dates]
        # The night session for the hold-out starts on the prior calendar date.
        night = "2025-09-30 21:00:00+08:00"
        daily = pd.DataFrame({"trading_day": dates, "first_bar_start": [*ts[:3], night]})
        es = pd.DataFrame({"event_id": [f"{identifier}_{date}" for date in dates], "instrument_id": identifier,
                           "sampling_day": dates, "event_time": ts, "available_at": ts,
                           "sample_contract": f"{code}2601", "sample_close": 100})
        events = es.assign(entry_day=[dates[0], dates[2], dates[3], dates[3]], entry_time=[ts[0], ts[2], night, ts[3]],
                           entry_contract=f"{code}2601", entry_open=100, gap_ratio=.1, gap_status="ok",
                           event_status="eligible", label_status="ok", y=1, touch="upper", ret=.01,
                           t1_actual_bar=[ts[1], night, ts[3], ts[3]], holding_days=1.0,
                           start_clock=[0., 1., 2., 3.], t1_clock=[1., 2., 3., 4.], t1_open=False)
        label = f"L1_Dynamic/scale_{k_l}"
        label_params = {"label_type": "L1_Dynamic", "k_L": k_l, "T": 7}
        labels = es
        if projection:
            daily = daily.assign(close=100, event_time=ts, mu_20=.01, sigma_20=.02, atr_20=.03)
            labels = es.assign(label_status="ok", y=[-1, 1, 1, 1], t1_actual_bar=[ts[1], ts[2], night, ts[3]])
            events = events.drop(index=1)
            es = es.drop(index=2)
            events = events.drop(index=2)
        write_output(folder, "market", {"daily": daily}, metadata)
        write_output(folder, "es", {"es": es}, {**metadata, "params": {"k_E": 1.25, "b_E_rule": "per product"}})
        write_output(folder, "gap", {"gap": es}, metadata)
        write_output(folder, "label", {"labels": labels}, {**metadata, "params": label_params}, label)
        write_output(folder, "event", {"events": events}, {**metadata, "params": {**label_params, "k_G": .5}}, f"{version}/{label}")
        return folder

    def test_configuration_comes_from_each_product_output_and_stale_runs_disappear(self):
        self._write_run("A", 1.75, "ES_variant")
        folder = self._write_run("B", 2.25, "ES_variant")
        groups = salt03._discover()
        found = {next(iter(runs.values())).configuration.k_l: set(runs) for runs in groups.values()}
        self.assertEqual(found, {1.75: {"DCE.A"}, 2.25: {"DCE.B"}})
        (folder / "outputs" / "es" / "params.json").touch()
        self.assertEqual([p for runs in salt03._discover().values() for p in runs], ["DCE.A"])

    def test_holdout_masks_entry_and_outcome_even_when_night_is_on_prior_calendar_day(self):
        self._write_run("A", 1.75)
        identifier = next(iter(salt03._discover()))
        summary = salt03.summary(identifier, "DCE.A")
        self.assertEqual(summary["counts"], {"daily": 3, "market": 3, "es": 3, "gap": 2, "label": 1})
        self.assertEqual(summary["reasons"], {"gap": {"entry_boundary": 1}, "label": {"label_boundary": 1}})
        rows = salt03.event_list(identifier, "es", "DCE.A", limit=20, offset=0)["rows"]
        self.assertIsNone(rows[0]["entry_open"])
        self.assertIsNone(rows[1]["y"])
        self.assertEqual(rows[2]["y"], 1)

    def test_projection_keeps_independent_sets_and_masks_holdout(self):
        self._write_run("A", 1.75, projection=True)
        identifier = next(iter(salt03._discover()))
        result = json.loads(salt03.projection(identifier, "DCE.A").body)
        self.assertEqual(result["points"], [[.01, .02, .03, 11], [.01, .02, .03, 5], [.01, .02, .03, 0]])

    def test_projection_axes_use_equal_weight_population_statistics(self):
        returns = [0.0] + [n / 1000 for n in range(1, 21)]
        frame = pd.DataFrame({"close": [100 * math.exp(r) for r in returns],
                              "prev_close": [100.] * 21, "tr_rel": [n / 1000 for n in range(21)]})
        coordinates = salt03._projection_axes(frame)
        self.assertTrue(coordinates.iloc[18].isna().all())
        self.assertAlmostEqual(coordinates.iloc[-1]["mu_20"], .0105)
        self.assertAlmostEqual(coordinates.iloc[-1]["sigma_20"], math.sqrt(399 / 12) / 1000)
        self.assertAlmostEqual(coordinates.iloc[-1]["atr_20"], .0105)
