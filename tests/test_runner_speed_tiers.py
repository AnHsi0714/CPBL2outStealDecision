import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent)); import pathsetup  # noqa: E402,F401
import unittest
from collections import Counter

from runner_speed_tiers import build_tier_table, runner_tier_of_state


def fake_lineup_at(rows, index, batting_side):
    return rows[index]["_lineup"]


def row(bases_slots, lineup):
    data = {"_lineup": lineup}
    for field, slot in bases_slots.items():
        data[field] = slot
    return data


class BuildTierTableTests(unittest.TestCase):
    def test_splits_on_attempt_thresholds(self):
        table = build_tier_table(Counter({"a": 10, "b": 9, "c": 3, "d": 2}))
        self.assertEqual(table, {"a": "fast", "b": "mid", "c": "mid", "d": "slow"})

    def test_rejects_overlapping_thresholds(self):
        with self.assertRaises(ValueError):
            build_tier_table(Counter({"a": 5}), fast_min=3, mid_min=3)


class RunnerTierOfStateTests(unittest.TestCase):
    def setUp(self):
        self.lineup = ["p1", "p2", "p3", "", "p5", "p6", "p7", "p8", "p9"]
        self.tiers = {"p1": "fast", "p2": "fast", "p3": "slow", "p5": "mid"}

    def state(self, slots):
        return [row(slots, self.lineup)]

    def test_empty_bases_is_tier_agnostic(self):
        rows = self.state({})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 0, self.tiers, fake_lineup_at), ""
        )

    def test_single_runner_uses_his_tier(self):
        rows = self.state({"FirstBase": "1"})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 1, self.tiers, fake_lineup_at), "fast"
        )

    def test_agreeing_runners_keep_the_tier(self):
        rows = self.state({"FirstBase": "1", "SecondBase": "2"})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 3, self.tiers, fake_lineup_at), "fast"
        )

    def test_disagreeing_runners_are_mixed(self):
        rows = self.state({"FirstBase": "1", "SecondBase": "3"})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 3, self.tiers, fake_lineup_at), "mixed"
        )

    def test_unknown_runner_identity_is_mixed(self):
        rows = self.state({"FirstBase": "4"})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 1, self.tiers, fake_lineup_at), "mixed"
        )

    def test_player_without_steal_record_counts_as_slow(self):
        rows = self.state({"FirstBase": "9"})
        self.assertEqual(
            runner_tier_of_state(rows, 0, "A", 1, self.tiers, fake_lineup_at), "slow"
        )


if __name__ == "__main__":
    unittest.main()
