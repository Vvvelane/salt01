"""SALT04 展示口径：保持原值、缺失不补零、刷新读取最新文件。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from recipe.parameters import METRICS, parameters


class ParameterResultsTests(unittest.TestCase):
    def test_saved_values_and_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "instruments.json"
            config.write_text(json.dumps({"DCE.M": {"name_cn": "豆粕"}, "CFFEX.IC": {"name_cn": "中证500"}}))
            for product, sharpe in [("CFFEX.IC", -.54), ("DCE.M", .68)]:
                folder = root / product.replace(".", "/") / "output" / "table"
                folder.mkdir(parents=True)
                pd.DataFrame({"route": ["base_ideal", "base_ideal", "base_real"], "n": [6, 18, 6], "sharpe": [sharpe, None, 9.9],
                              "annual_return": [-.08, .24, 9.9], "max_drawdown": [1.41, .07, 9.9]}).to_csv(folder / "metrics.csv", index=False)
            with patch("recipe.parameters.SALT04", root), patch("recipe.parameters.INSTRUMENTS", config):
                result = parameters()
                self.assertEqual([p["id"] for p in result["products"]], ["DCE.M", "CFFEX.IC"])
                self.assertEqual(result["ns"], [6, 18])
                self.assertEqual(result["rows"][0]["sharpe"], -.54)
                self.assertEqual(result["rows"][0]["max_drawdown"], 1.41)
                self.assertIsNone(result["rows"][1]["sharpe"])
                json.dumps(result, allow_nan=False)
                path = root / "CFFEX/IC/output/table/metrics.csv"
                frame = pd.read_csv(path)
                frame.loc[0, "sharpe"] = .12
                frame.to_csv(path, index=False)
                self.assertEqual(parameters()["rows"][0]["sharpe"], .12)

    def test_real_results_match_artifacts(self):
        from recipe.parameters import SALT04, ROUTE

        result = parameters()
        shown = {(r["product"], r["n"]): r for r in result["rows"]}
        expected = 0
        for path in SALT04.glob("*/*/output/table/metrics.csv"):
            frame = pd.read_csv(path)
            frame = frame[frame["route"] == ROUTE]                   # 只展示一条线路
            expected += len(frame)
            for row in frame.to_dict("records"):
                point = shown[(f"{path.parents[3].name}.{path.parents[2].name}", row["n"])]
                for metric in METRICS:
                    if pd.isna(row[metric]):
                        self.assertIsNone(point[metric])
                    else:
                        self.assertAlmostEqual(point[metric], row[metric], places=11)
        self.assertEqual(len(shown), expected)


if __name__ == "__main__":
    unittest.main()
