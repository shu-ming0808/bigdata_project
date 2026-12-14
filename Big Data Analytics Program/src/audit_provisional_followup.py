"""Test the consequence of following course selections into the provisional 1151 snapshot."""
import pandas as pd

from analyze_switch_paths import ORDER, construct, eligible, fit, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, KEYS, save


def compare_windows(anchors, primary_codes):
    counts, models = [], []
    for horizon in (1, 2, 3):
        observed = observed_followup(anchors, horizon)
        provisional = observed.order.add(horizon).eq(ORDER["1151"])
        standard = observed[~provisional]
        standard_codes = eligible(standard).target.unique()
        scopes = [("primary_courses", primary_codes), ("standard_courses", standard_codes),
                  ("all_candidates", observed.target.unique())]
        for label, codes in scopes:
            fixed = {}
            for scope, sample in [("through_1142", standard), ("include_1151", observed)]:
                data = eligible(sample[sample.target.isin(codes)]).copy()
                data["provisional"] = data.order.add(horizon).eq(ORDER["1151"])
                data["selected_provisional"] = data["any"] * data.provisional
                summary = data.groupby("post", as_index=False).agg(
                    starts=("seq", "size"), selected=("any", "sum"), courses=("target", "nunique"),
                    provisional_starts=("provisional", "sum"), selected_provisional=("selected_provisional", "sum"))
                counts.append(summary.assign(horizon=horizon, scope=scope, courses_scope=label))
                models.append(dict(horizon=horizon, scope=scope, courses_scope=label,
                                   **fit(data, FIXED, "any_selection")))
                fixed[scope] = data
            base = fixed["through_1142"]
            expanded = fixed["include_1151"].set_index(KEYS)
            index = base.set_index(KEYS).index
            if not index.isin(expanded.index).all() or expanded.loc[index, "seq"].tolist() != base.seq.tolist():
                raise ValueError("Adding a semester must preserve outcomes for already observed start windows")
    return pd.concat(counts, ignore_index=True), pd.DataFrame(models)


def main():
    events, _, enrolments, catalog, _, roster = load(audit=True, include_roster=True, provisional_followup=True)
    anchors = broad_followup_anchors(catalog, enrolments, roster)
    counts, models = compare_windows(anchors, eligible(construct(events)).target.unique())
    save("provisional_followup_counts", counts)
    save("provisional_followup_models", models)
    print(f"Wrote {len(models)} selection-window models.", flush=True)


if __name__ == "__main__":
    main()
