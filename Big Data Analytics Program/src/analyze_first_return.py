"""First return to any English-taught professional elective in eight observed semesters."""
import argparse
from collections import Counter
from pathlib import Path

import pandas as pd

from pathway_methods import markdown_table
from sequential_pattern_methods import prefixspan, support_counts

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT / "outputs/elective_sequences_non_english_major/all_elective_patterns.csv"
OUTPUT = PROJECT / "outputs/elective_return"


def first_returns(patterns):
    """One first return per student. Each horizon uses a complete observable window."""
    windows = {h: Counter() for h in range(1, 8)}
    risk = {h: Counter() for h in range(1, 8)}
    for row in patterns.itertuples(index=False):
        seq = row.pattern
        n = int(row.n)
        if len(seq) != 8 or set(seq) - {"0", "1"} or n <= 0 or n != row.n:
            raise ValueError("Expected eight visible binary terms and positive integer frequencies")
        if "1" not in seq:
            continue
        after = seq[seq.index("1") + 1:]
        first = after.find("1") + 1
        for h in range(1, len(after) + 1):
            category = first if 0 < first <= h else 0
            windows[h][category] += n
            if first == 0 or first >= h:
                risk[h]["at_risk"] += n
                risk[h]["first_returns"] += n * (first == h)
    fixed = pd.DataFrame([
        dict(horizon=h, observable=sum(counts.values()), immediate=counts[1],
             delayed=sum(n for offset, n in counts.items() if offset >= 2),
             not_yet=counts[0], ever_returned=sum(counts.values()) - counts[0])
        for h, counts in windows.items()
    ])
    hazards = pd.DataFrame([
        dict(offset=h, at_risk=c["at_risk"], first_returns=c["first_returns"])
        for h, c in risk.items()
    ])
    hazards["return_pct"] = 100 * hazards.first_returns / hazards.at_risk.replace(0, float("nan"))
    return fixed, hazards, windows


def anchored_patterns(patterns, horizon=3, min_support=50):
    """Mine binary participation motifs on windows of identical follow-up length."""
    frequency = Counter()
    for row in patterns.itertuples(index=False):
        j = row.pattern.find("1")
        if j >= 0 and j + horizon < len(row.pattern):
            frequency[row.pattern[j:j + horizon + 1]] += int(row.n)
    sequences = list(frequency)
    weights = [frequency[s] for s in sequences]
    frequent = prefixspan(sequences, weights, min_support=min_support, max_length=horizon + 1)
    return pd.DataFrame([
        dict(pattern="".join(motif), **support_counts(sequences, motif, weights))
        for motif in sorted(frequent, key=lambda item: (len(item), item)) if len(motif) >= 2
    ], columns=["pattern", "support", "contiguous_support", "anchored_support"])


def main(source, output):
    patterns = pd.read_csv(source, dtype={"pattern": str})
    if patterns.pattern.duplicated().any():
        raise ValueError("Expected one count per distinct pattern")
    fixed, risk, windows = first_returns(patterns)
    row = fixed.set_index("horizon").loc[3]
    if row.observable == 0 or row.observable == row.immediate:
        raise ValueError("Three-term window has insufficient follow-up for the report")
    output.mkdir(exist_ok=True, parents=True)
    fixed.to_csv(output / "first_return_by_horizon.csv", index=False)
    risk.to_csv(output / "first_return_risk.csv", index=False)
    anchored_patterns(patterns).to_csv(output / "binary_prefixspan.csv", index=False)
    denom = row.observable - row.immediate
    rows = pd.DataFrame({
        "第一次再修出現在哪一期": ["下一期", "後第 2 期", "後第 3 期", "三期都沒再修"],
        "人數": [windows[3][h] for h in (1, 2, 3, 0)]
    })
    rows["占三期可見者（%）"] = (100 * rows["人數"] / row.observable).round(1)
    text = f"""# 第一次修英語專業選修後，還會在多久之內再修？

首次可見選入目標選修的學期作為起點。再次選入任何一門符合條件的課即為再修，同一人只算第一次回來。樣本限八期均可觀察的大學部學生，八期中曾屬英美系者已排除。起點不代表正式年級；成績不決定是否參與。

## 同一群人追滿三期

{markdown_table(rows)}

在 {row.observable:,} 人中，{row.ever_returned:,} 人（{100*row.ever_returned/row.observable:.1f}%）三期內至少再修一次。首次後隔期沒修的 {denom:,} 人中，{row.delayed:,} 人（{100*row.delayed/denom:.1f}%）於後第 2 或第 3 期回來。若只看下學期，會漏掉這批延後再修者。這裡的延後再修特指第一次再修，與「曾經中斷後回來」的分類不同，例如 101 已在下一期第一次再修。

## 納入仍有觀察機會的人

各追蹤長度另列於 first_return_by_horizon.csv。first_return_risk.csv 的分母只含該期仍可見且此前尚未再修的學生。每一列都列出當期可觀察人數，不能把逐列比例直接相加。固定三期比較傾向較早開始者。首次在第八期的人沒有任何後續學期可供判斷。

## 選課環境

同系供給和實際跨系選修的比較見 [系所與學期圖](../elective_sequences_non_english_major/department_term_supply.png)。本系供給以學士班單師英語專業選修班數計；學生實際選入可以來自其他系或非學士班。選入後停修仍計參與，收錄班別無法證明每人都有資格或名額。
"""
    (output / "首次修讀後多久再修.md").write_text(text, encoding="utf-8")
    print(rows.to_string(index=False))
    print(fixed.head(3).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    main(args.input, args.output)
