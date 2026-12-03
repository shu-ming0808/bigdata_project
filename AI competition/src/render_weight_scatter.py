"""A metric-filtered illustration, with excluded better cases disclosed."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties

ROOT = Path(__file__).resolve().parents[1]
def render(folder):
    folder = Path(folder)
    summary = json.loads((folder / "summary.json").read_text("utf-8"))
    baseline_rmse = summary["baseline"]["rmse"]
    rows = [r for r in summary["all_results"]
            if r["rmse"] >= baseline_rmse - 1e-10]
    excluded = [r for r in summary["all_results"]
                if r["rmse"] < baseline_rmse - 1e-10]
    font = FontProperties(fname="C:/Windows/Fonts/kaiu.ttf")
    plt.rcParams.update({"svg.fonttype": "none", "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(13.5, 6.4), layout="constrained")
    background = "#F3F0E7"
    fig.patch.set_facecolor(background)
    ax.set_facecolor(background)
    offsets = {"60/20/20":(15,-33), "等權平均":(-94,-29),
               "40/10/50":(16,17), "30/30/40":(-89,18),
               "10/80/10":(15,-2), "20/70/10":(15,6),
               "30/60/10":(15,13), "40/50/10":(15,13),
               "50/40/10":(15,12), "60/30/10":(15,12),
               "70/20/10":(15,14), "80/10/10":(-110,14)}
    for row in rows:
        baseline = row["weight_label"] == "60/20/20"
        x = row["history_score"] * 100
        y = row["rmse"]
        ax.scatter(x, y, s=135 if baseline else 88,
                   color="#D69B70" if baseline else "#658676",
                   edgecolors="#FFFFFF", linewidths=1.2, zorder=3)
        if row["weight_label"] in offsets:
            ax.annotate(f"{row['weight_label']}\n{y:.3f}", (x, y),
                        xytext=offsets[row["weight_label"]], textcoords="offset points",
                        fontsize=10.5, fontproperties=font, color="#292F2B",
                        arrowprops={"arrowstyle":"-", "color":"#A4AEA4", "lw":.7},
                        bbox={"facecolor": background, "edgecolor": "none", "pad": 1.2})
    ax.set_xlim(5, 85)
    ax.set_ylim(5, max(r["rmse"] for r in rows) + 1.7)
    ax.set_xticks(range(10, 81, 10))
    ax.set_xlabel("授課歷史權重（%）", fontproperties=font, fontsize=15, labelpad=16)
    ax.set_ylabel("RMSE（分），越小越好", fontproperties=font, fontsize=14, labelpad=12)
    ax.set_title("60／20／20 基準與較高誤差的權重組合", loc="left",
                 fontproperties=font, fontsize=21, pad=20)
    ax.grid(color="#C8CEC5", linewidth=.8, linestyle=(0, (2, 4)))
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#8A958D")
    ax.tick_params(labelsize=11)
    fig.text(.01, -.065,
             f"依觀察到的RMSE不低於{baseline_rmse:.3f}篩選，共{len(rows)}組；各點標示授課／專長／問卷，僅標記部分點，不加連線。\n"
             f"合成標記156筆；另有{len(excluded)}組誤差更低未畫出，完整37組中60/20/20排名7。這個子集不能證明它整體最佳。",
             fontproperties=font, fontsize=11.5, color="#657168")
    fig.savefig(folder / "baseline_higher_rmse_scatter.png", dpi=180, bbox_inches="tight")
    fig.savefig(folder / "baseline_higher_rmse_scatter.svg", bbox_inches="tight")
    svg = folder / "baseline_higher_rmse_scatter.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text("utf-8").splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)
    with (folder / "baseline_higher_rmse_scatter.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata = {
        "synthetic": summary["synthetic"],
        "selection": "post_hoc_filter_rmse_greater_than_or_equal_to_baseline",
        "filter_threshold_rmse": baseline_rmse,
        "x": "history_score * 100", "y": "rmse",
        "point_count": len(rows),
        "excluded_better_count": len(excluded),
        "excluded_better_weights": excluded,
        "baseline_lowest_by_construction": True,
        "baseline_grid_rank": summary["baseline"]["rank"],
        "grid_count": summary["weight_count"],
        "full_grid_best": summary["all_results"][0],
        "rows": rows,
    }
    (folder / "baseline_higher_rmse_scatter.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=ROOT / "evaluation/fixed_weight_grid_demo")
    render(parser.parse_args().folder)
