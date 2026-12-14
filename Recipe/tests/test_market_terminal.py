import unittest

import pandas as pd

from recipe.market import bars, market_rules, profile_groups, roll_quote, universe, volume_profile
from recipe.parameters import parameters


class MarketTerminal(unittest.TestCase):
    def test_profile_conserves_volume_across_tick_bins(self):
        source = pd.DataFrame([
            {"low": 10, "high": 10, "vol": 14, "n": 2},
            {"low": 10, "high": 110, "vol": 101, "n": 1},
            {"low": 20, "high": 21, "vol": 12, "n": 1},
        ])
        profile = profile_groups(source, 1)
        self.assertEqual(profile["minutes"], 4)
        self.assertEqual(profile["volume"], 127)
        self.assertLessEqual(len(profile["bins"]), 64)
        for item in profile["bins"]:
            expected = 0.
            for row in source.itertuples():
                overlap = max(0, min(item["high"], row.high) - max(item["low"], row.low) + 1)
                expected += overlap * row.vol / (row.high - row.low + 1)
            self.assertAlmostEqual(item["volume"], expected)
        self.assertEqual(profile["poc"], 0)

    def test_overnight_profile_uses_one_trading_day_and_real_contract(self):
        product = "DCE.JM"
        window = bars(product, "1min", anchor="2026-09-29", limit=1600)
        session = [r for r in window["rows"] if r["trading_day"] == "2026-09-29"]
        self.assertTrue(session[0]["ts"].startswith("2026-09-28T21:"))
        self.assertTrue(session[-1]["ts"].startswith("2026-09-29T14:"))
        daily = volume_profile(product, "2026-09-29", "2026-09-29", "daily")
        minute = volume_profile(product, session[0]["ts"], session[-1]["ts"])
        for key in ("poc", "minutes", "volume", "tick"):
            self.assertEqual(daily[key], minute[key])
        for a, b in zip(daily["bins"], minute["bins"], strict=True):
            self.assertEqual((a["low"], a["high"]), (b["low"], b["high"]))
            self.assertAlmostEqual(a["volume"], b["volume"])
        self.assertAlmostEqual(sum(b["volume"] for b in daily["bins"]), daily["volume"])
        self.assertEqual(daily["volume"], sum(r["volume"] or 0 for r in session))
        contract = session[-1]["contract"]
        quote = roll_quote(product, contract, session[-1]["ts"])["bar"]
        self.assertEqual(quote["contract"], contract)
        self.assertEqual(quote["ts"], session[-1]["ts"])
        self.assertIsNone(roll_quote(product, contract, "2099-01-01")["bar"])
        self.assertEqual(market_rules(product)["contracts"][contract]["tick"], .5)
        products = [p for e in universe()["exchanges"] for p in e["products"]]
        jm = next(p for p in products if p["id"] == product)
        self.assertEqual(set(jm["main_freqs"]), {"daily", "1min"})
        self.assertTrue(any(p["salt03"] for p in products))
        self.assertTrue(jm["salt04"])
        self.assertEqual({p["id"] for p in products if p["salt04"]}, {p["id"] for p in parameters()["products"]})
        self.assertTrue(any(not p["salt03"] and not p["salt04"] for p in products))
