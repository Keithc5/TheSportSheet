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

    def test_seed_advances_evening_finals_without_cached_provider_results(self):
        seed = json.loads((Path(__file__).resolve().parents[1] / "data" / "darts-draw-seed.json").read_text())
        if seed["season"] != "2026/27":
            self.skipTest("Historical 2026/27 seed has been replaced for a new season")
        competitions.validate_seed(seed)
        results = competitions.result_index(seed["results"])
        for players, scores in [
            (["Michael van Gerwen", "Ryan Joyce"], [2, 4]),
            (["Beau Greaves", "Rob Cross"], [2, 4]),
            (["Luke Littler", "Cor Dekker"], [4, 1]),
        ]:
            final = results[competitions.pair_key(players)]
            self.assertEqual(final["scores"], scores)
            self.assertGreaterEqual(len({s["url"] for s in final["sources"]}), 2)
        rounds = competitions.advance(seed, seed["results"])
        self.assertEqual([sum(winner is not None for _, winner in row) for row in rounds[:5]], [64, 32, 16, 2, 0])
        self.assertTrue(any(set(players) == {"Luke Littler", "Rob Cross"} and winner is None for players, winner in rounds[4]))
        self.assertTrue(any(set(players) == {"Ryan Joyce", "Dave Chisnall"} and winner is None for players, winner in rounds[3]))
        self.assertTrue(all(all(players) for players, _ in rounds[3]))
