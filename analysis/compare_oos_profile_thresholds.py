"""比較「樣本內打者檔」與「樣本外打者檔」算出的損益兩平門檻。

pipeline/model_batter_decisions.py 預設用 --year 那一季自己的整季成績建打者檔，
等於回頭算門檻；球季進行中拿不到那些打席。加 --profile-years 可改用別的球季建檔。
這支腳本把兩種輸出逐筆對起來，回答「只有上一季資料時，門檻會差多少」。

用法（先跑過兩種模型）：
    python pipeline/model_batter_decisions.py --year 2025 --start 1 --end 360
    python pipeline/model_batter_decisions.py --year 2025 --start 1 --end 360 --profile-years 2024
    python analysis/compare_oos_profile_thresholds.py --year 2025 --profile-years 2024
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent)); import pathsetup  # noqa: E402,F401
import argparse
import csv
import json
from pathlib import Path
from statistics import median, quantiles

KEY_FIELDS = ("GameSno", "InningSeq", "VisitingHomeType", "StateRowIndex")


def load_rows(path: Path) -> dict[tuple[str, ...], dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"找不到 {path}，請先跑對應的 model_batter_decisions.py")
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = {}
        for row in csv.DictReader(file):
            rows[tuple(str(row.get(field, "")) for field in KEY_FIELDS)] = row
    return rows


def valid_threshold(row: dict[str, str]) -> float | None:
    raw = row.get("BreakEvenSuccessRate")
    if raw in (None, "", "None"):
        return None
    value = float(raw)
    return value if 0 <= value <= 1 else None


def describe(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    ordered = sorted(values)
    deciles = quantiles(ordered, n=10) if len(ordered) >= 10 else []
    return {
        "n": len(ordered),
        "median": median(ordered),
        "mean": sum(ordered) / len(ordered),
        "p10": deciles[0] if deciles else ordered[0],
        "p90": deciles[-1] if deciles else ordered[-1],
        "min": ordered[0],
        "max": ordered[-1],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True, help="決策點所在的球季")
    parser.add_argument(
        "--profile-years", required=True, help="樣本外打者檔的來源球季，逗號分隔"
    )
    parser.add_argument("--kind-code", default="A")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=360)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    args = parser.parse_args()

    tag = f"{args.year}_{args.kind_code}_{args.start}-{args.end}"
    source = "-".join(piece.strip() for piece in args.profile_years.split(","))
    in_sample = load_rows(args.output_dir / f"cpbl_decision_model_{tag}.csv")
    out_sample = load_rows(
        args.output_dir / f"cpbl_decision_model_oos_{source}_to_{tag}.csv"
    )

    shared = sorted(set(in_sample) & set(out_sample))
    pairs: list[tuple[float, float, int]] = []
    for key in shared:
        inside = valid_threshold(in_sample[key])
        outside = valid_threshold(out_sample[key])
        if inside is None or outside is None:
            continue
        slot = int(in_sample[key].get("HitterLineup") or 0)
        pairs.append((inside, outside, slot))

    if not pairs:
        raise SystemExit("兩份輸出沒有可比對的決策點")

    diffs = [outside - inside for inside, outside, _ in pairs]
    abs_diffs = [abs(diff) for diff in diffs]
    by_slot = {}
    for slot in range(1, 10):
        slot_pairs = [(i, o) for i, o, s in pairs if s == slot]
        if not slot_pairs:
            continue
        by_slot[str(slot)] = {
            "samples": len(slot_pairs),
            "median_in_sample": median([i for i, _ in slot_pairs]),
            "median_out_of_sample": median([o for _, o in slot_pairs]),
            "median_abs_diff": median([abs(o - i) for i, o in slot_pairs]),
        }

    summary = {
        "year": args.year,
        "profile_years": source,
        "decisions_compared": len(pairs),
        "decisions_in_sample_only": len(set(in_sample) - set(out_sample)),
        "decisions_out_of_sample_only": len(set(out_sample) - set(in_sample)),
        "median_in_sample": median([i for i, _, _ in pairs]),
        "median_out_of_sample": median([o for _, o, _ in pairs]),
        "median_shift_pp": (
            median([o for _, o, _ in pairs]) - median([i for i, _, _ in pairs])
        ) * 100,
        "per_decision_diff_pp": {
            key: value * 100 for key, value in describe(diffs).items() if key != "n"
        },
        "per_decision_abs_diff_pp": {
            key: value * 100 for key, value in describe(abs_diffs).items() if key != "n"
        },
        "share_within_5pp": sum(1 for d in abs_diffs if d <= 0.05) / len(abs_diffs),
        "share_within_10pp": sum(1 for d in abs_diffs if d <= 0.10) / len(abs_diffs),
        "by_hitter_lineup": by_slot,
    }

    path = args.output_dir / f"cpbl_oos_profile_comparison_{source}_to_{tag}.json"
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"摘要：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
