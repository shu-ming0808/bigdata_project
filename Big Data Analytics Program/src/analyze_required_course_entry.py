"""Estimate when department cohorts are first observed selecting a professional required course."""

import pandas as pd

from analyze_switch_paths import ORDER, OUT, TERMS, eligible, fit, load
from audit_switch_pathways import save

# NCU CME undergraduate curriculum lists these three as the core group B options.
MATERIALS_BASKET = {"CH2026", "CH4049", "CH4051"}


def cohort_roster(roster):
    # Exclude the left edge and the spring-entry proxy to reduce misclassified starting cohorts.
    baseline = roster.sort_values("order").drop_duplicates("student_key")
    return baseline.loc[baseline.term_code.str.endswith("1") & baseline.term_code.ne(TERMS[0]),
                        ["student_key", "order", "department_code"]].rename(
                            columns={"order":"entry","department_code":"opening"})


def first_selections(registration):
    return (registration.sort_values("term_code")
            .drop_duplicates(["student_key","opening","course_code"])
            [["student_key","opening","course_code","term_code"]]
            .assign(first=lambda frame:frame.term_code.map(ORDER))
            .drop(columns="term_code"))


def estimate_expected_position(courses, first, cohorts):
    """Use only enrolments observed before the language change to pick a course's usual position."""
    counts = courses.merge(first,on=["opening","course_code"],validate="many_to_many").merge(
        cohorts,on=["student_key","opening"],validate="many_to_one")
    counts["position"] = counts["first"]-counts.entry+1
    counts = counts[counts["first"].lt(counts.switch) & counts.position.between(1,8)]
    counts = counts.groupby(["target","course_code","position"]).size().rename("n").reset_index()
    counts["n_prior"] = counts.groupby(["target","course_code"]).n.transform("sum")
    counts = counts.sort_values(["n","position"],ascending=[False,True]).drop_duplicates(["target","course_code"])
    counts["mode_share"] = counts.n/counts.n_prior
    return courses.merge(counts,on=["target","course_code"],how="left",validate="one_to_one")


def candidate_pairs(catalog, first, cohorts):
    manifest = pd.read_csv(OUT/"study_courses.csv",dtype=str)
    required = catalog[catalog.professional & catalog.degree.eq("學士班") & catalog.attr.str.contains("必修")].copy()
    identity = required[["course_code","course_name","dept_name","opening"]].drop_duplicates()
    targets = manifest.merge(identity,left_on=["department","course_code","course_name"],
                             right_on=["dept_name","course_code","course_name"],validate="one_to_one")
    targets = targets[["opening","course_code","course_name","first_english_term"]]
    targets["switch"] = targets.first_english_term.map(ORDER)
    targets["target"] = targets.course_code
    target_modes = estimate_expected_position(targets,first,cohorts)
    target_modes["screen"] = "eligible"
    for i, course in target_modes.iterrows():
        if pd.isna(course.n_prior) or course.n_prior < 20 or course.mode_share < .65:
            target_modes.loc[i,"screen"] = "no_stable_pre_position"
            continue
        if (course.position-1) % 2 != course.switch % 2:
            target_modes.loc[i,"screen"] = "mode_season_differs"
            continue
        offerings = required[required.opening.eq(course.opening) & required.course_code.eq(course.course_code)]
        needed = [course.switch-4,course.switch-2,course.switch,course.switch+2]
        g = offerings[offerings.order.isin(needed)]
        if set(needed) != set(g.order) or not g.solo.all():
            target_modes.loc[i,"screen"] = "course_schedule_missing"
    save("required_entry_screen",target_modes.drop(columns="opening"))
    kept = target_modes[target_modes.screen.eq("eligible")].copy()
    stable = (required.groupby(["opening","course_code"]).agg(
        mandarin=("lang",lambda s:s.eq("國語").all()), solo=("solo","all"), unique_name=("course_name","nunique"),
        terms=("order","nunique")).reset_index())
    stable = stable[stable.mandarin & stable.solo & stable.unique_name.eq(1) & stable.terms.ge(4)]
    controls = kept[["target","opening","switch","position"]].rename(columns={"position":"expected_position"})
    controls = controls.merge(stable[["opening","course_code"]],on="opening")
    controls = estimate_expected_position(controls,first,cohorts)
    controls = controls[controls.position.eq(controls.expected_position) & controls.n_prior.ge(20) &
                        controls.mode_share.ge(.65)].copy()
    controls = controls.merge(required.groupby(["opening","course_code"]).order.agg(set).rename("offered").reset_index(),
                              on=["opening","course_code"],validate="many_to_one")
    controls = controls[controls.apply(lambda r: {r.switch-4,r.switch-2,r.switch,r.switch+2}.issubset(r.offered),
                                       axis=1)]
    save("required_entry_comparators",controls.drop(columns=["opening","offered"]))
    return kept,controls


def follow_cohorts(kept, controls, first, cohorts, roster, horizon):
    anchors = kept[["target","opening","switch","position"]].merge(cohorts,on="opening")
    anchors["expected"] = anchors.entry+anchors.position-1
    anchors["rel"] = anchors.expected-anchors.switch
    anchors = anchors[anchors.rel.isin([-4,-2,0,2]) & anchors.expected.add(horizon).le(ORDER["1142"])].copy()
    lookup = roster.set_index(["student_key","order"]).department_code
    for lag in range(horizon+1):
        at = pd.MultiIndex.from_arrays([anchors.student_key,anchors.expected+lag])
        values = lookup.reindex(at).to_numpy()
        anchors = anchors[pd.Series(values,index=anchors.index).eq(anchors.opening)].copy()
    anchors["post"] = anchors.rel.ge(0).astype(int)
    anchors["term_code"] = anchors.expected.map(dict(enumerate(TERMS)))
    anchors["entry_term"] = anchors.entry.map(dict(enumerate(TERMS)))
    anchor_keys = ["student_key","target"]
    anchors = anchors.merge(first.rename(columns={"course_code":"target"}),
                            on=["student_key","opening","target"],how="left",validate="one_to_one")
    if anchors.duplicated(anchor_keys).any():
        raise ValueError("Each cohort member should appear once per target course")
    seen_in_time = anchors["first"].le(anchors.expected).fillna(False)
    seen_by_end = anchors["first"].le(anchors.expected+horizon).fillna(False)
    anchors["by_expected"] = seen_in_time.astype(int)
    anchors["by_end"] = seen_by_end.astype(int)
    anchors["late_catchup"] = anchors.by_end-anchors.by_expected
    anchors["seq"] = "000"  # Used only as the non-null row count in the shared regression helper.
    anchors = eligible(anchors)
    anchors["comparable"] = anchors.target.isin(controls.target)
    controls_join = anchors[anchor_keys+["opening","expected","post","term_code"]].merge(
        controls[["target","opening","course_code"]],on=["target","opening"],validate="many_to_many")
    controls_join = controls_join.merge(first,on=["student_key","opening","course_code"],
                                        how="left",validate="many_to_one")
    controls_join["control_expected"] = controls_join["first"].le(controls_join.expected).fillna(False).astype(int)
    controls_join["control_end"] = controls_join["first"].le(controls_join.expected+horizon).fillna(False).astype(int)
    comparator = controls_join.groupby(anchor_keys)[["control_expected","control_end"]].mean()
    anchors = anchors.join(comparator,on=anchor_keys,validate="one_to_one")
    anchors["paired_expected"] = anchors.by_expected-anchors.control_expected
    anchors["paired_end"] = anchors.by_end-anchors.control_end
    anchors["paired_catchup"] = anchors.paired_end-anchors.paired_expected
    return anchors


def compare_subsets(anchors):
    """Check whether comparison changes when a course or entire opening department is left out."""
    paired=anchors[anchors.comparable]
    reports=[]
    for column in ("target","opening"):
        for omitted in paired[column].unique():
            sample=paired[paired[column].ne(omitted)]
            for result in ("paired_expected","paired_end","paired_catchup"):
                row=fit(sample,[],result,result)
                reports.append(dict(omitted_type=column,omitted=omitted,**row))
    save("required_entry_leave_one",reports)


def check_followup_selection(at_expected, fully_visible):
    keys = ["student_key","target"]
    full_keys = fully_visible.set_index(keys).index
    denominator = at_expected.assign(visible_through_end=at_expected.set_index(keys).index.isin(full_keys))
    visible = denominator.groupby(["target","post"]).agg(
        n=("by_expected","size"), selected=("by_expected","sum"),
        complete=("visible_through_end","sum")).reset_index()
    by_day = fully_visible.groupby(["target","post"]).agg(
        known_by_day=("by_expected","sum"), known_by_end=("by_end","sum")).reset_index()
    visible = visible.merge(by_day,on=["target","post"],how="left",validate="one_to_one").fillna(
        {"known_by_day":0,"known_by_end":0})
    visible["confirmed_by_end"] = visible.selected + visible.known_by_end-visible.known_by_day
    visible["possible_by_end"] = visible.confirmed_by_end + visible.n-visible.complete - (
        visible.selected-visible.known_by_day)
    assert visible.possible_by_end.le(visible.n).all()
    save("required_entry_selection_bounds",visible)
    totals = visible.groupby("post")[["n","selected","complete","confirmed_by_end","possible_by_end"]].sum()
    totals["low"] = totals.confirmed_by_end/totals.n
    totals["high"] = totals.possible_by_end/totals.n
    save("required_entry_selection_bound_totals",totals.reset_index())


def check_materials_basket(anchors, first, catalog):
    sample = anchors[anchors.target.eq("CH4049")].copy()
    group = first[first.opening.eq("3004") & first.course_code.isin(MATERIALS_BASKET)]
    options = sample[["student_key","post","term_code","expected"]].merge(
        group[["student_key","course_code","first"]],on="student_key",how="left")
    alternative = options.course_code.isin(MATERIALS_BASKET-{"CH4049"})
    options["any_expected"] = options["first"].le(options.expected).fillna(False)
    options["any_end"] = options["first"].le(options.expected+2).fillna(False)
    options["alternative_expected"] = alternative & options.any_expected
    options["alternative_end"] = alternative & options.any_end
    fields = ["any_expected","any_end","alternative_expected","alternative_end"]
    flags = options.groupby("student_key")[fields].max()
    sample = sample.join(flags,on="student_key",validate="one_to_one")
    sample["target_only"] = sample.by_expected.eq(1) & ~sample.alternative_expected
    sample["both"] = sample.by_expected.eq(1) & sample.alternative_expected
    sample["alternative_only"] = sample.by_expected.eq(0) & sample.alternative_expected
    save("required_entry_materials_basket",sample.groupby(["post","term_code"]).agg(n=("target","size"),
        target_expected=("by_expected","sum"),target_end=("by_end","sum"),
        **{field:(field,"sum") for field in fields+["target_only","both","alternative_only"]}).reset_index())
    offerings = catalog[catalog.opening.eq("3004") & catalog.course_code.isin(MATERIALS_BASKET) &
                        catalog.term_code.isin(sample.term_code.unique())]
    save("required_entry_materials_offered",offerings.groupby(
        ["term_code","course_code","lang"]).size().rename("sections").reset_index())


def main():
    _, _, registration, catalog, _, roster = load(audit=True,include_roster=True)
    first = first_selections(registration)
    cohorts = cohort_roster(roster)
    targets,controls = candidate_pairs(catalog,first,cohorts)
    print(f"Verified {len(targets)} candidates with a stable historical selection term.",flush=True)
    counts, estimates = [], []
    for horizon in (0,2):
        anchors = follow_cohorts(targets,controls,first,cohorts,roster,horizon)
        if horizon==0:
            at_expected = anchors
        outcomes = ["by_expected","by_end","late_catchup","control_expected","control_end"]
        counts.append(anchors.groupby(["target","post","entry_term"]).agg(n=("target","size"),
            **{field:(field,"mean") for field in outcomes}).reset_index().assign(horizon=horizon))
        for label,data in [("catalog",anchors),("without_documented_choice",anchors[anchors.target.ne("CH4049")])]:
            for outcome in ("by_expected","by_end","late_catchup"):
                for scope in ["pooled","calendar"]:
                    row = fit(data,["term_code"] if scope=="calendar" else [],outcome,outcome)
                    estimates.append(dict(horizon=horizon,scope=scope,course_scope=label,**row))
            compared = data[data.comparable]
            for outcome in ("by_expected","by_end","late_catchup","paired_expected","paired_end","paired_catchup"):
                row = fit(compared,[],outcome,outcome)
                estimates.append(dict(horizon=horizon,scope="same_cohorts_with_comparator",course_scope=label,**row))
        if horizon==2:
            compare_subsets(anchors)
            check_followup_selection(at_expected,anchors)
            check_materials_basket(anchors,first,catalog)
    save("required_entry_cohorts",pd.concat(counts,ignore_index=True))
    save("required_entry_models",estimates)
    print("Saved cohort selection timing and within-student reference comparisons.",flush=True)


if __name__ == "__main__":
    main()
