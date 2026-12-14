"""Compare cumulative professional English elective participation over five semesters."""

import numpy as np
import pandas as pd

from analyze_switch_paths import ORDER, construct, eligible, fit, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, save


def compare_horizons(anchors, original_codes):
    """Keep the denominator fixed across horizons and assess later observation separately."""
    summaries, models = [], []
    complete = observed_followup(anchors,5)
    mature = anchors[anchors.order.le(ORDER["1142"]-5)]
    for sample,population,duration in [
        ("broader_five_complete",complete,5),
        ("original_codes_five_complete",complete[complete.target.isin(original_codes)],5),
        ("three_complete_mature",observed_followup(mature,3),3),
    ]:
        population = eligible(population)
        results = population.copy()
        previous = pd.Series(0,index=results.index)
        for horizon in range(1,duration+1):
            seen = results.seq.str[:horizon].str.contains("1").astype(int)
            new = seen-previous
            results[f"by_{horizon}"] = seen
            results[f"first_{horizon}"] = new
            previous = seen
        outcomes = [f"{prefix}_{h}" for prefix in ("by","first") for h in range(1,duration+1)]
        if duration==5:
            outcomes.append("late_after_three")
            results["late_after_three"] = results.by_5-results.by_3
            if sample=="broader_five_complete":
                by_course = results.groupby(["target","post"]).agg(
                    n=("seq","size"),by_3=("by_3","sum"),by_5=("by_5","sum")).reset_index()
                save("longer_followup_course",by_course)
                sensitivity = []
                for column in ("target","opening"):
                    for omitted in sorted(results[column].unique()):
                        reduced = results[results[column].ne(omitted)]
                        for outcome in ("by_3","by_5","late_after_three"):
                            sensitivity.append(dict(removed_type=column,removed=omitted,
                                                    **fit(reduced,FIXED,outcome,outcome)))
                save("longer_followup_leaveout",sensitivity)
        for outcome in outcomes:
            for post,side in results.groupby("post"):
                summaries.append(dict(sample=sample,outcome=outcome,post=post,n=len(side),
                                      selected=int(side[outcome].sum()),courses=side.target.nunique()))
            models.append(dict(sample=sample,**fit(results,FIXED,outcome,outcome)))
    save("longer_followup_counts",summaries)
    estimates = pd.DataFrame(models)
    for sample in ("broader_five_complete","original_codes_five_complete"):
        picked = estimates[estimates["sample"].eq(sample)].set_index("model").pp
        assert np.isclose(picked.by_5-picked.by_3,picked.late_after_three)
    save("longer_followup_models",estimates)

    # Bound what the cohort eligible for five calendar semesters could have done.
    # The first three semesters are observed for everyone in this denominator.
    base = eligible(observed_followup(mature,3)).copy()
    last = base[["bit4","bit5"]]
    base["lower"] = base["any"] | last.eq(1).any(axis=1)
    base["upper"] = base.lower | last.isna().any(axis=1)
    base["complete"] = last.notna().all(axis=1)
    audit = base.groupby(["target","post"]).agg(n=("seq","size"),lower=("lower","sum"),
                                               upper=("upper","sum"),complete=("complete","sum")).reset_index()
    save("longer_followup_coverage",audit)
    pooled = audit.groupby("post")[["n","lower","upper","complete"]].sum()
    assert np.less_equal(pooled.lower,pooled.upper).all() and np.less_equal(pooled.upper,pooled.n).all()
    save("longer_followup_bounds",pooled.reset_index())


def main():
    source, _, registration, catalog, _, roster = load(audit=True,include_roster=True)
    original = eligible(construct(source))
    anchors = broad_followup_anchors(catalog,registration,roster,max_followup=5)
    compare_horizons(anchors,original.target.unique())
    print("Saved fixed-denominator cumulative enrolment and five-semester visibility bounds.",flush=True)


if __name__=="__main__":
    main()
