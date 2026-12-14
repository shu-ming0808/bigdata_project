"""Summarize professional English-required exposures and their observed support."""

import numpy as np
import pandas as pd

from analyze_switch_paths import construct, eligible, fit, load
from audit_switch_pathways import FIXED, KEYS, link_windows, save


def count_distinct_courses(events, selected, label):
    counts = selected.drop_duplicates(KEYS+["opening","course_code"]).groupby(KEYS).size()
    return counts.reindex(events.set_index(KEYS).index,fill_value=0).rename(label).to_numpy()


def build_exposure(events, enrolments):
    required = enrolments[enrolments.degree.eq("學士班") & enrolments.attr.eq("必修")].copy()
    required = required[~required.allocation_label.eq("停修") & ~required.registration_label.isin(["停修","未到"])]
    linked = link_windows(events,required,(-2,-1,0))
    matched_department = linked.target.map(events.drop_duplicates("target").set_index("target").opening)
    focal = linked.opening.eq(matched_department) & linked.course_code.eq(linked.target)
    other = linked[~focal]
    code_is_english = other.teaching_language.eq("英語")
    counts = {}
    for label, terms in [("past",other.lag.lt(0)),("concurrent",other.lag.eq(0))]:
        counts[f"{label}_eng"] = count_distinct_courses(events,other[terms & code_is_english],f"{label}_eng")
        counts[f"{label}_all"] = count_distinct_courses(events,other[terms],f"{label}_all")
    for label in ["past","concurrent"]:
        assert (counts[f"{label}_eng"]<=counts[f"{label}_all"]).all()
    return events.assign(**counts)


def cross_classify(events):
    # Once the anchor itself is added to concurrent exposure, it is mechanically
    # part of the treatment. Keep it out of the comparison cells.
    x = events.assign(concurrent_bin=events.concurrent_eng.clip(upper=3),
                      prior_bin=events.past_eng.clip(upper=2))
    save("required_exposure_counts",x.groupby(["post","concurrent_bin"]).agg(
        n=("any","size"),later=("any","sum"),average_other_required=("concurrent_all","mean")).reset_index())
    save("required_exposure_by_course",x.groupby(["target","post"]).agg(
        n=("any","size"), eng=("concurrent_eng","mean"), all_courses=("concurrent_all","mean"),
        previous_eng=("past_eng","mean"),any_other=("concurrent_eng",lambda s:s.gt(0).mean()),
        any_later=("any","mean")).reset_index())
    save("required_exposure_sequence",x.groupby(["post","concurrent_bin","seq"]).size().rename("n").reset_index())
    save("required_exposure_same_term_courses",x.groupby(["post","concurrent_bin","prior_bin"]).agg(
        n=("any","size"), later=("any","sum"), multiple_later=("freq",lambda s:s.ge(2).sum())).reset_index())
    candidates = []
    for label,data in [("all",x),("no_other_concurrent",x[x.concurrent_eng.eq(0)]),
                       ("at_least_one_other_concurrent",x[x.concurrent_eng.gt(0)]),
                       ("no_other_prior",x[x.past_eng.eq(0)]),
                       ("no_other_either",x[x.past_eng.eq(0) & x.concurrent_eng.eq(0)])]:
        sample = eligible(data)
        for outcome in ("any","bit1","delayed"):
            result = fit(sample,FIXED,f"{label}_{outcome}",outcome)
            candidates.append(dict(group=label,**result))
    save("required_exposure_models",candidates)


def compare_common_support(events):
    """Contrast before/after on directly comparable measured cells. Reference weights are harmonic."""
    output = []
    within_course = ["target","position","home","baseline"]
    within_department = ["opening","term_code","position","home","baseline"]
    for definition, groups in [
        ("same_course_position",within_course),
        ("prior_exposure",within_course+["past_bin"]),
        ("prior_and_concurrent",within_course+["past_bin","concurrent_bin"]),
        ("same_calendar_department",within_department),
        ("same_calendar_department_and_exposures",within_department+["past_bin","concurrent_bin"]),
    ]:
        x = events.assign(past_bin=events.past_eng.clip(upper=2),
                          concurrent_bin=events.concurrent_eng.clip(upper=2))
        by = x.groupby(groups+["post"]).agg(n=("any","size"), y=("any","mean")).unstack("post")
        for minimum in (3,10):
            overlap = by[by[("n",0)].ge(minimum) & by[("n",1)].ge(minimum)]
            before = overlap[("n",0)]
            after = overlap[("n",1)]
            if overlap.empty:
                output.append(dict(definition=definition,minimum=minimum,cells=0,targets=0,before=0,after=0,
                                   harmonic_difference_pp=np.nan))
                continue
            weights = before*after/(before+after)
            mean = np.average(overlap[("y",1)]-overlap[("y",0)],weights=weights)
            output.append(dict(definition=definition,minimum=minimum,cells=len(overlap),
                               targets=overlap.index.get_level_values("target").nunique() if "target" in groups else np.nan,before=int(before.sum()),
                               after=int(after.sum()),harmonic_difference_pp=100*mean))
    save("required_exposure_support",output)


def directly_compared_stages(events):
    # Describe how the exposure bins are distributed by the observation position and calendar term.
    # This preserves differences in curriculum timing rather than treating course counts as a dose.
    x = events.assign(had_other=events.concurrent_eng.gt(0))
    grouped = x.groupby(["position","post","had_other"]).agg(
        n=("any","size"),later=("any","sum"),first_next=("bit1","sum"),
        later_first=("delayed","sum")).reset_index()
    save("required_exposure_stage",grouped)
    save("required_exposure_calendar",x.groupby(["term_code","post","had_other"]).agg(
        n=("any","size"),later=("any","sum")).reset_index())


def main():
    source, _, enrolments, _, _, _ = load(audit=True,include_roster=True)
    events = eligible(construct(source)).reset_index(drop=True)
    print(f"Verified {len(events)} starts.",flush=True)
    exposure = build_exposure(events,enrolments)
    cross_classify(exposure)
    compare_common_support(exposure)
    directly_compared_stages(exposure)
    print("Saved concurrent and prior exposure counts, sequences and overlap diagnostics.",flush=True)


if __name__ == "__main__":
    main()
