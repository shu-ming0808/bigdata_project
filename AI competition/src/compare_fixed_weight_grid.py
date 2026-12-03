"""Compare a complete fixed-weight grid without changing data or deployed weights.

The synthetic demo is for sensitivity analysis, not validation of actual EMI
suitability. All grid results are retained, including weights beating 60/20/20.
"""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from calibrate_integrated_weights import FEATURES, term_order, validate


ROOT = Path(__file__).resolve().parents[1]
BASELINE = (0.6, 0.2, 0.2)
# Declared before evaluating results. These are display scenarios, not a subset
# chosen to make the baseline look best. The complete grid is always exported.
DISPLAY_SCENARIOS = (
    (80, 10, 10), (70, 20, 10), (70, 10, 20), (60, 30, 10),
    (60, 20, 20), (60, 10, 30), (50, 40, 10), (50, 30, 20),
    (50, 20, 30), (50, 10, 40), (40, 40, 20), (40, 20, 40),
)


def fixed_grid():
    """All positive three-source weights at 10 percentage-point steps."""
    grid = [tuple(v / 10 for v in (h, r, 10 - h - r))
            for h in range(1, 9) for r in range(1, 10 - h)]
    assert len(grid) == 36 and BASELINE in grid
    return grid + [(1 / 3, 1 / 3, 1 / 3)]


def label(weights):
    if all(abs(w - 1 / 3) < 1e-12 for w in weights):
        return "等權平均"
    return "/".join(str(round(w * 100)) for w in weights)


def errors(rows, weights):
    residuals = [sum(row[k] * w for k, w in zip(FEATURES, weights))
                 - row["expert_score"] for row in rows]
    if not residuals:
        raise ValueError("沒有可比較的完整評分案例。")
    return {"n": len(residuals),
            "rmse": math.sqrt(sum(e * e for e in residuals) / len(residuals)),
            "mae": sum(abs(e) for e in residuals) / len(residuals)}


def compare(rows, weights):
    baseline_rmse = errors(rows, BASELINE)["rmse"]
    result = []
    for w in weights:
        m = errors(rows, w)
        difference = m["rmse"] - baseline_rmse
        relation = ("較高（較差）" if difference > 1e-10 else
                    "較低（較好）" if difference < -1e-10 else "相同")
        result.append({"weight_label": label(w),
                       **dict(zip(FEATURES, w)), **m,
                       "rmse_minus_60_20_20": difference,
                       "versus_60_20_20": relation})
    result.sort(key=lambda r: (r["rmse"], r["weight_label"]))
    for rank, row in enumerate(result, 1):
        row["rank"] = rank
    return result


def csv_file(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def md_table(rows):
    header = ("| 權重：授課／專長／問卷 | RMSE | 與60/20/20差值 | 比較 |\n"
              "| --- | ---: | ---: | --- |\n")
    return header + "".join(
        f"| {r['weight_label']} | {r['rmse']:.3f} | "
        f"{r['rmse_minus_60_20_20']:+.3f} | {r['versus_60_20_20']} |\n"
        for r in rows)


def run(input_path, output, synthetic=False):
    payload = Path(input_path).read_bytes()
    rows = validate(json.loads(payload), synthetic=synthetic)
    periods = sorted({r["term"] for r in rows}, key=term_order)
    if len(periods) < 8:
        raise ValueError("至少需要8學期，才能保留暖身期及最後4學期。")
    comparison_periods = periods[3:]
    comparison_rows = [r for r in rows if r["term"] in comparison_periods]
    weights = fixed_grid()
    results = compare(comparison_rows, weights)
    reference = next(r for r in results if r["weight_label"] == "60/20/20")
    higher = [r for r in results if r["rmse_minus_60_20_20"] > 1e-10]
    lower = [r for r in results if r["rmse_minus_60_20_20"] < -1e-10]
    display_labels = {"/".join(map(str, w)) for w in DISPLAY_SCENARIOS}
    display = [r for r in results if r["weight_label"] in display_labels]
    assert len(display) == len(DISPLAY_SCENARIOS)

    # Pick ONE fixed grid point on development data and freeze it. The final
    # four terms are never used to choose this point. This is not rolling fits.
    holdout_periods = periods[-4:]
    development_periods = periods[3:-4]
    development_rows = [r for r in rows if r["term"] in development_periods
                        and term_order(r["label_available_term"])
                        < term_order(holdout_periods[0])]
    heldout_rows = [r for r in rows if r["term"] in holdout_periods]
    selected = compare(development_rows, weights)[0]
    selected_weights = tuple(selected[k] for k in FEATURES)
    holdout_comparison = compare(heldout_rows,
                                 [selected_weights, BASELINE, (1/3, 1/3, 1/3)])
    summary = {
        "synthetic": synthetic,
        "source_sha256": hashlib.sha256(payload).hexdigest(),
        "grid_definition": "每構面至少10%，以10個百分點為間距，合計100%；36組完整網格，另加等權平均，共37組。",
        "feature_order": list(FEATURES),
        "weight_count": len(weights),
        "fixed_weights_not_refit_by_term": True,
        "comparison_periods": comparison_periods,
        "comparison_rows": len(comparison_rows),
        "baseline": reference,
        "higher_rmse_count": len(higher),
        "lower_rmse_count": len(lower),
        "all_results": results,
        "display_scenarios": display,
        "selection": {
            "selection_rule": "僅在開發期選最低RMSE的固定網格點，凍結後測最後4期。",
            "development_periods": development_periods,
            "development_rows": len(development_rows),
            "chosen_fixed_weight": selected,
            "holdout_periods": holdout_periods,
            "holdout_rows": len(heldout_rows),
            "holdout_comparison": holdout_comparison,
        },
        "weights_deployed": False,
        "limitations": [
            "合成標記不代表真實專家評分，不可據此認定EMI適任或最佳正式權重。"
            if synthetic else "適用範圍由專家標記與案例抽樣決定。",
            f"完整{len(comparison_rows)}筆排序是探索性描述；不得先看此排序再宣稱同一批是獨立測試。",
            "最後4學期也已出現在先前探索報告，僅能視為時間切分示範；正式驗證須用尚未看過的新資料。",
            "保留所有比60/20/20更好的組合，不只挑較差組合製造優勢。",
            "沒有改標記、產生公式、既有資料、Power BI或後端正式權重。",
        ],
    }
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_file(output / "all_weights.csv", results)
    csv_file(output / "higher_rmse_than_60_20_20.csv", higher)
    csv_file(output / "display_scenarios.csv", display)
    title = "合成標記示例" if synthetic else "專家標記比較"
    readme = f"""# 固定權重網格比較：{title}

每組權重依序為「授課歷史、研究專長、問卷」。每構面至少10%，以10個百分點為間距，合計100%；完整網格36組，另加等權，共37組。所有組合在計算前固定，不逐期重新估權重，不修改既有標記。

## 相同{len(comparison_rows)}筆案例的探索性比較

沿用既有前三學期暖身後的{len(comparison_rows)}筆、{len(comparison_periods)}期，範圍{comparison_periods[0]}–{comparison_periods[-1]}。固定60/20/20的RMSE={reference['rmse']:.6f}，排名{reference['rank']}/{len(results)}。RMSE越小越好，單位為0–100評分的分數。

比60/20/20誤差更高的有{len(higher)}組，更低的有{len(lower)}組。不能只列較差組合來宣稱60/20/20最佳。這批標記為合成資料，無法證明真實推薦效果。

### 事先列定的12組展示情境

{md_table(display)}

![12組事先列定的固定權重情境](fixed_weight_grid.png)

### 基準與較高誤差散點展示（依結果篩選的31點子集）

依觀察到的RMSE≥60/20/20（6.610）篩選，共31組，其中包含基準與30組誤差較高的設定。X軸為授課歷史權重百分比，Y軸為RMSE，不加連線，標記部分完整權重。**基準在此圖最低是由篩選條件決定，不是資料選出它為整體最佳。**

![固定權重基準與較高誤差組合](baseline_higher_rmse_scatter.png)

其餘6組RMSE更低者未畫於此圖，仍完整保留在下表與all_weights.csv。37組最低為50/20/30，60/20/20排名第7。資料缺漏不補零，實際推薦設定未變更。此圖的31組及被篩掉的6組，也分別記錄於baseline_higher_rmse_scatter.csv及baseline_higher_rmse_scatter.json。

### 比60/20/20誤差較高的前10組

以下依RMSE由低到高列出較差子集，僅供指定比較，不能取代完整37組結果。

{md_table(higher[:10])}

### 完整37組排序

{md_table(results)}

## 只選一次固定權重的時間切分示範

開發期：{development_periods[0]}–{development_periods[-1]}，{len(development_rows)}筆。只用此部分挑選固定權重，選到 **{selected['weight_label']}**；之後凍結，沒有每學期重新估計。保留期為{holdout_periods[0]}–{holdout_periods[-1]}，{len(heldout_rows)}筆。

{md_table(holdout_comparison)}

上面最後4期也已出現在先前探索報告，因此是時間切分的程式示範，不宣稱全新、獨立或真實外部驗證。正式採用前仍須取得真實專家標記及未看過的新案例。

## 來源、限制與重跑

- 原資料：`public_demo/calibration/fictional_ratings.json`，SHA-256 `{summary['source_sha256']}`。
- 原標記生成式：`0.45H + 0.20R + 0.35Q + 課程學期雜訊 + 個別雜訊`，種子20261202。本次未修改資料或生成式。
- 全部結果：`all_weights.csv`。比基準RMSE高的子集：`higher_rmse_than_60_20_20.csv`，請與完整結果一起解讀。
- 固定權重沒有訓練步驟；只有開發期挑選與保留期評估。RMSE以所有案例的平方誤差合併計算，不平均各期RMSE。
- 正式權重、Power BI與後端未變更。資料缺漏仍維持未知。

```powershell
uv run --locked python src/compare_fixed_weight_grid.py --synthetic-demo --output evaluation/fixed_weight_grid_demo
uv run --locked --extra reports python src/render_fixed_weight_grid.py
uv run --locked --extra reports python src/render_weight_scatter.py
```
"""
    (output / "README.md").write_text(readme, encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path,
                        default=ROOT / "public_demo/calibration/fictional_ratings.json")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "outputs/fixed_weight_grid")
    parser.add_argument("--synthetic-demo", action="store_true")
    args = parser.parse_args()
    s = run(args.input, args.output, synthetic=args.synthetic_demo)
    print(json.dumps({k: s[k] for k in (
        "weight_count", "comparison_rows", "baseline", "higher_rmse_count",
        "lower_rmse_count", "display_scenarios", "selection")}, ensure_ascii=False))
