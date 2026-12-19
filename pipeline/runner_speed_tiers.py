"""把球員依當季盜壘嘗試次數分成快／中／慢三級，供推進池分級使用。

模型預設的壘包推進抽樣自聯盟整體（同 base-out state 與打席結果），不分跑者，
所以「快腿從二壘回得來的機率比平均高」這件事沒有被算進門檻。這支模組提供分級
表，讓 model_batter_decisions.py 的 --runner-tier 可以只用同一級跑者的歷史推進
樣本重建池子，估計跑者速度對門檻的影響上限。

分級用「當季盜壘嘗試次數」而非成功率：次數少時成功率全是雜訊，而嘗試次數同時
反映腳程與教練對腳程的評價，是比較穩的速度代理。
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent)); import pathsetup  # noqa: E402,F401
from collections import Counter
from typing import Any

from find_2out_first_base import (
    as_int,
    half_key,
    is_steal_failure,
    is_steal_success,
)

TIERS = ("fast", "mid", "slow")
TIER_LABELS = {"fast": "快", "mid": "中", "slow": "慢"}
BASE_FIELDS = (("FirstBase", 1), ("SecondBase", 2), ("ThirdBase", 4))


def count_steal_attempts(
    games: dict[int, list[dict[str, Any]]],
    lineup_at,
) -> Counter[str]:
    """數每位球員當季的盜壘嘗試次數（成功＋失敗，取一壘跑者）。"""
    attempts: Counter[str] = Counter()
    for rows in games.values():
        for index, row in enumerate(rows):
            content = str(row.get("Content") or "")
            if not (is_steal_success(content) or is_steal_failure(content)):
                continue
            _, batting_side = half_key(row)
            lineup = list(lineup_at(rows, index, batting_side))
            slot = as_int(row.get("FirstBase"), 0)
            if not 1 <= slot <= 9:
                continue
            runner = lineup[slot - 1]
            if runner:
                attempts[runner] += 1
    return attempts


def build_tier_table(
    attempts: Counter[str], fast_min: int = 10, mid_min: int = 3
) -> dict[str, str]:
    """回傳 {球員 Acnt: 級別}；沒出現在 attempts 的球員一律視為慢。"""
    if fast_min <= mid_min:
        raise ValueError("fast_min 必須大於 mid_min")
    table: dict[str, str] = {}
    for runner, count in attempts.items():
        if count >= fast_min:
            table[runner] = "fast"
        elif count >= mid_min:
            table[runner] = "mid"
        else:
            table[runner] = "slow"
    return table


def runner_tier_of_state(
    rows: list[dict[str, Any]],
    index: int,
    batting_side: str,
    bases: int,
    tiers: dict[str, str],
    lineup_at,
) -> str:
    """這個打席開始時，壘上跑者的共同級別。

    空壘回傳 ""（與級別無關，所有池子都收）；壘上跑者級別不一致或查不到身分
    回傳 "mixed"（任何分級池子都不收）。
    """
    if not bases:
        return ""
    lineup = list(lineup_at(rows, index, batting_side))
    found: set[str] = set()
    for field, bit in BASE_FIELDS:
        if not bases & bit:
            continue
        slot = as_int(rows[index].get(field), 0)
        if not 1 <= slot <= 9:
            return "mixed"
        runner = lineup[slot - 1]
        if not runner:
            return "mixed"
        found.add(tiers.get(runner, "slow"))
    if len(found) != 1:
        return "mixed"
    return found.pop()
