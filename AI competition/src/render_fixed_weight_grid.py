"""Render all predeclared display scenarios, preserving better comparisons."""

import argparse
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
    rows = summary["display_scenarios"]
    font = FontProperties(fname="C:/Windows/Fonts/kaiu.ttf")
    baseline = summary["baseline"]["rmse"]
    plt.rcParams.update({"svg.fonttype": "none", "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(14.6, 6.8), layout="constrained")
    fig.patch.set_facecolor("#F3F0E7")
    ax.set_facecolor("#F3F0E7")
    colors = ["#D69B70" if r["weight_label"] == "60/20/20" else
              "#658676" if r["rmse"] < baseline else "#B8C5BB" for r in rows]
    bars = ax.bar(range(len(rows)), [r["rmse"] for r in rows], color=colors, width=.69)
    ax.axhline(baseline, color="#99704F", linestyle="--", linewidth=1)
    ax.set_xticks(range(len(rows)), [r["weight_label"] for r in rows])
    ax.set_ylim(0, 11.7)
    ax.set_ylabel("RMSE（分），越小越好", fontproperties=font, fontsize=13)
    ax.set_xlabel("固定權重：授課歷史／研究專長／教師問卷", fontproperties=font, fontsize=14, labelpad=14)
    ax.set_title("12 組事先列定的固定權重情境", fontproperties=font, fontsize=22, loc="left", pad=20)
    ax.tick_params(axis="x", labelsize=10)
    ax.tick_params(axis="y", labelsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#8A958D")
    ax.grid(axis="y", color="#D6D6CA", linewidth=.6)
    ax.set_axisbelow(True)
    for bar, row in zip(bars, rows):
        ax.text(bar.get_x() + bar.get_width()/2, row["rmse"]+.14,
                f"{row['rmse']:.3f}", ha="center", fontsize=11, color="#292F2B",
                bbox={"facecolor": "#F3F0E7", "edgecolor": "none", "pad": .3})
    ax.text(.99, .97, "橘色：60／20／20\n深綠：RMSE較低　淺綠：RMSE較高",
            transform=ax.transAxes, ha="right", va="top", fontproperties=font,
            fontsize=12, color="#485C50")
    fig.text(.01, -.055,
             f"合成資料，{summary['comparison_rows']}筆；完整比較共{summary['weight_count']}組，60/20/20排名{summary['baseline']['rank']}。僅作權重敏感度示範，非真實推薦效果。",
             fontproperties=font, fontsize=11, color="#6A756D")
    fig.savefig(folder / "fixed_weight_grid.png", dpi=180, bbox_inches="tight")
    fig.savefig(folder / "fixed_weight_grid.svg", bbox_inches="tight")
    svg = folder / "fixed_weight_grid.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text("utf-8").splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=ROOT / "evaluation/fixed_weight_grid_demo")
    render(parser.parse_args().folder)
