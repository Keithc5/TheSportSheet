"""Regression for a reviewed final advancing through the official 2026/27 seed."""
import json
import unittest
from pathlib import Path
import fetch_competitions as competitions


class ReviewedDay16Test(unittest.TestCase):
    def test_seed_advances_bunting_without_cached_provider_results(self):
        seed = json.loads((Path(__file__).resolve().parents[1] / "data" / "darts-draw-seed.json").read_text())
        if seed["season"] != "2026/27":
            self.skipTest("Historical 2026/27 seed has been replaced for a new season")
        competitions.validate_seed(seed)
        results = competitions.result_index(seed["results"])
        final = results[competitions.pair_key(["Stephen Bunting", "Raymond van Barneveld"])]
        self.assertEqual(final["scores"], [4, 1])
        self.assertGreaterEqual(len({s["url"] for s in final["sources"]}), 2)
        rounds = competitions.advance(seed, seed["results"])
        self.assertIn((["Stephen Bunting", "Raymond van Barneveld"], "Stephen Bunting"), rounds[2])
        self.assertTrue(any(set(players) == {"Ross Smith", "Stephen Bunting"} for players, _ in rounds[3]))
