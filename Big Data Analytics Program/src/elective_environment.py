"""Local descriptive charts for opportunity by department and first return after a break."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties


def describe_environment(panel, selected, supply, output):
    keys = ["department_code", "term_code"]
    enroll = selected.assign(
        cross=selected.offering_department_code.ne(selected.department_code)
    ).groupby(keys).agg(selections=("offering_id", "size"), cross=("cross", "sum"))
    grid = panel.groupby(keys).size().rename("visible_students").to_frame().join(enroll)
    grid = grid.join(supply.set_index(["opening_department", "term_code"]).home_supply
                     .rename_axis(keys)).fillna(0).astype(int).reset_index()
    grid["cross_pct"] = 100 * grid.cross / grid.selections.replace(0, np.nan)
    grid.to_csv(output / "department_term_supply.csv", index=False, encoding="utf-8-sig")

    plot_grid = grid.pivot(index="department_code", columns="term_code", values="home_supply")
    cross_grid = grid.pivot(index="department_code", columns="term_code", values="cross_pct")
    plt.rcParams["font.family"] = FontProperties(fname=r"C:\Windows\Fonts\kaiu.ttf").get_name()
    fig, axes = plt.subplots(1, 2, figsize=(13, max(6, .23 * len(plot_grid) + 2)), layout="constrained")
    for ax, values, title, label, maximum in zip(
            axes, (plot_grid, cross_grid), ("本系學士班英語專業選修供給", "選入者的跨系修課比例"),
            ("班數", "跨系選入筆數／全部目標選入筆數（%）"), (None, 100)):
        cmap = plt.get_cmap("Blues").with_extremes(bad="#c9c9c9")
        chart = ax.imshow(values, aspect="auto", interpolation="nearest", cmap=cmap, vmin=0, vmax=maximum)
        ax.set_xticks(range(len(values.columns)), values.columns, rotation=90)
        ax.set_yticks(range(len(values)), values.index, fontsize=8)
        ax.set(xlabel="學期", ylabel="學生當期系所代碼", title=title)
        fig.colorbar(chart, ax=ax, orientation="horizontal", shrink=.82, label=label)
    fig.suptitle("八期樣本的開課與跨系修課　灰色代表缺少該格分母")
    fig.savefig(output / "department_term_supply.png", dpi=160)
    plt.close(fig)

    ordered = panel.sort_values(["student_key", "order"]).copy()
    first = ordered.order.where(ordered.active).groupby(ordered.student_key).transform("min")
    risk = ordered.loc[ordered.order.gt(first)].copy()
    risk["events_before"] = risk.groupby("student_key").active.cumsum() - risk.active.astype(int)
    risk = risk.loc[risk.events_before.eq(0)].copy()
    risk["offset"] = (risk.order - first.loc[risk.index]).astype(int)
    risk["home_offered"] = risk.home_supply.gt(0)
    risk.groupby(["offset", "home_offered"]).agg(
        at_risk=("active", "size"), first_returns=("active", "sum"),
        return_rate=("active", "mean")
    ).reset_index().to_csv(output / "first_return_by_supply.csv", index=False)

    # Supplementary grade audit. Only aggregate statistics of observed classes are written.
    valid = selected.score_ok & selected.credits_num.gt(0) & selected.allocation_label.ne("停修")
    classes = selected.assign(valid_grade=selected.grade_num.where(valid),
                              withdrawn=selected.allocation_label.eq("停修")).groupby(
        ["term_code", "offering_id"]).agg(
        selections=("offering_id","size"), scored=("valid_grade","count"),
        withdrawals=("withdrawn","sum"), median=("valid_grade","median"),
        q1=("valid_grade",lambda s: s.quantile(.25)), q3=("valid_grade",lambda s: s.quantile(.75)))
    classes["other_unscored"] = classes.selections - classes.scored - classes.withdrawals
    # Restrict class summaries to at least ten valid scores. Never display small-class values.
    keep = classes.loc[classes.scored.ge(10)].copy()
    keep.to_csv(output / "class_grade_summary.csv", encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(8.5, 4.6), layout="constrained")
    rank = keep.sort_values("median").reset_index(drop=True)
    if len(rank):
        ax.fill_between(np.arange(1, len(rank)+1), rank.q1, rank.q3, color="#d5dde2", label="各班中間一半成績")
        ax.plot(np.arange(1, len(rank)+1), rank["median"], color="#253d51", label="各班中位數")
        ax.legend()
    ax.set(xlabel="依中位數排序的班別", ylabel="成績（分）", ylim=(0,100),
           title="附圖　八期研究樣本中，有至少十筆有效成績的班別")
    fig.savefig(output / "class_grade_distribution.png", dpi=150)
    plt.close(fig)
