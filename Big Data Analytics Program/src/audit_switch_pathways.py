"""Assess who contributes to the language-switch contrasts and verify specific course paths."""
from itertools import combinations

import numpy as np
import pandas as pd

from analyze_switch_paths import OUT, TERMS, construct, eligible, fit, load


FIXED = ["term_code", "position", "baseline", "home"]
KEYS = ["student_key", "target"]
# 110 通訊系官方課程規劃，第 7 頁。替代課號屬同一個選項。
CO_OPTIONS = {
    "microcomputers": {"CO3006"},
    "discrete_math": {"CO3019", "CE2003"},
    "organization": {"CO3020", "CE3001", "EE3035"},
    "operating_systems": {"CE3002"},
    "deep_learning": {"EE3054"},
}


def save(name, rows):
    pd.DataFrame(rows).to_csv(OUT / f"audit_{name}.csv", index=False, encoding="utf-8-sig")


def link_windows(events, enrolments, offsets):
    # Offsets are semester positions relative to the first observed anchor enrolment.
    index = events[KEYS + ["order", "post", "department_code", "home"]]
    offsets = pd.DataFrame({"lag": offsets})
    windows = index.merge(offsets, how="cross")
    windows["term_code"] = (windows.order + windows.lag).map(dict(enumerate(TERMS)))
    return windows.merge(enrolments, on=["student_key", "term_code"])


def flag_enrolment(events, links, name):
    observed = links.set_index(KEYS).index
    return pd.Series(events.set_index(KEYS).index.isin(observed), index=events.index, name=name, dtype=int)


def weighting_audit(events):
    # FWL: the weights below reproduce the adjusted coefficient times the observed outcomes.
    n = events.groupby(["target", "post"]).seq.transform("size").to_numpy()
    categories = pd.get_dummies(events[["target", "term_code", "position", "baseline"]].astype(str),
                                drop_first=True, dtype=float)
    design = np.column_stack([np.ones(len(events)), categories, events.home])
    weighted = design / np.sqrt(n[:, None])
    treatment = events.post.to_numpy() / np.sqrt(n)
    residual = treatment - weighted @ np.linalg.lstsq(weighted, treatment, rcond=None)[0]
    scale = residual @ residual
    audit = events[["target", "term_code", "rel", "post"]].copy()
    audit["information_fraction"] = residual ** 2 / scale
    audit["signed_weight"] = residual / np.sqrt(n) / scale
    audit["absolute_weight"] = audit.signed_weight.abs()
    audit["opposite_sign"] = ((audit.post.eq(1) & audit.signed_weight.lt(0)) |
                              (audit.post.eq(0) & audit.signed_weight.gt(0))).astype(int)
    audit["opposite_weight"] = audit.absolute_weight * audit.opposite_sign
    audit["contribution_pp"] = 100 * audit.signed_weight * events["any"].to_numpy()
    assert np.isclose(audit.contribution_pp.sum(), fit(events, FIXED, "check")["pp"])
    for key in ["target", "term_code", "rel"]:
        save(f"support_by_{key}", audit.groupby(key).agg(
            starts=("post", "size"), post=("post", "sum"),
            information_fraction=("information_fraction", "sum"), contribution_pp=("contribution_pp", "sum"),
            absolute_weight=("absolute_weight", "sum"), opposite_weight=("opposite_weight", "sum"),
            opposite_rows=("opposite_sign", "sum")).reset_index())


def pathways(events, english, enrolments, catalog):
    future = (1, 2, 3)
    english_links = link_windows(events, english, future)
    all_links = link_windows(events, enrolments, future)
    plan_option = all_links.course_code.map({code: name for name, codes in CO_OPTIONS.items() for code in codes})
    plan = all_links[all_links.target.eq("CO3004") & plan_option.notna()].assign(option=plan_option)
    eligible_anchor = events[events.target.eq("CO3004") & events.home.eq(1)].copy()
    plan = plan[plan.home.eq(1)]
    alt = {name: flag_enrolment(eligible_anchor, plan[plan.option.eq(name)], name) for name in CO_OPTIONS}
    alt["any_except_microcomputers"] = pd.DataFrame(alt).drop(columns="microcomputers").max(axis=1)
    alt["any_in_basket"] = pd.DataFrame(alt).max(axis=1)
    alt["at_least_two_options"] = pd.DataFrame(alt)[list(CO_OPTIONS)].sum(axis=1).ge(2)
    observed = eligible_anchor.assign(**alt)
    basket = observed.groupby("post")[list(alt)].sum().astype(int)
    basket.insert(0, "starts", observed.groupby("post").size())
    save("co3004_options", basket.reset_index())
    save("co3004_options_by_term", observed.groupby(["term_code", "rel", "post"]).agg(
        starts=("student_key", "size"), microcomputers=("microcomputers", "sum"),
        other=("any_except_microcomputers", "sum"), basket=("any_in_basket", "sum"),
        two=("at_least_two_options", "sum")).reset_index())

    previous_micro = link_windows(eligible_anchor, enrolments[enrolments.course_code.eq("CO3006")], (-2, -1, 0))
    equal_codes = {"CO3006", "EE3046", "CE2012"}
    equal_courses = link_windows(eligible_anchor, enrolments[enrolments.course_code.isin(equal_codes)], (-2, -1, 0, *future))
    save("co3004_micro_route", equal_courses.groupby(["post", "lag", "course_code", "teaching_language"])
         .student_key.nunique().rename("n").reset_index())
    previous = eligible_anchor.assign(
        previous_micro=flag_enrolment(eligible_anchor, previous_micro, "previous_micro"),
        previous_or_following_equivalent=flag_enrolment(eligible_anchor, equal_courses, "equivalent"),
        follow_micro=alt["microcomputers"])
    previous["both"] = previous.previous_micro * previous.follow_micro
    save("co3004_previous_microcomputers", previous.groupby(["post","term_code","position"]).agg(
        starts=("post","size"), previous=("previous_micro","sum"), following=("follow_micro","sum"),
        both=("both","sum"), through_equivalent=("previous_or_following_equivalent","sum")).reset_index())

    cme = all_links[all_links.target.eq("CH2006") & all_links.course_code.eq("CH8071")]
    # Use semester-level catalog and calendar, including students outside the restricted cohort.
    cohorts = (enrolments[enrolments.course_code.eq("CH8071") & enrolments.opening.eq("3004")]
               .groupby(["term_code", "degree", "teaching_language"]).student_key.nunique().rename("n").reset_index())
    save("ch8071_total_undergrad", cohorts)
    case_degree = (cme.groupby(["post", "degree", "teaching_language"]).student_key.nunique().rename("n").reset_index())
    save("ch8071_selected_degree", case_degree)
    case = events[events.target.eq("CH2006")].copy()
    for name, choices in [("electronic_materials",cme), ("english_elective",english_links),
                          ("english_excluding_electronic_materials",english_links[english_links.course_code.ne("CH8071")])]:
        case[name] = flag_enrolment(case, choices, name)
    case["home_electronic_materials"] = case.home * case.electronic_materials
    save("ch2006_branches", case.groupby(["post","term_code"]).agg(starts=("student_key","size"),
        home=("home","sum"), electronic_materials=("electronic_materials","sum"),
        home_electronic_materials=("home_electronic_materials","sum"), english_elective=("english_elective","sum"),
        english_excluding_electronic_materials=("english_excluding_electronic_materials","sum")).reset_index())
    core_courses = {"CO3006", "CH8071", "EC3008", "CO3004", "CH2006", "EC2003"}
    history = catalog[catalog.course_code.isin(core_courses)].groupby(
        ["course_code", "term_code", "lang", "attr", "degree", "solo"],
        dropna=False).size().rename("classes").reset_index()
    save("case_catalog", history)

    # Count bachelor-only outcomes on the same students. Removing a destination from the
    # broad outcome counts a student if they also selected at least one remaining course.
    focused = english_links[english_links.degree.eq("學士班")]
    outcomes = {
        "bachelor_only": flag_enrolment(events, focused, "bachelor_only"),
        "exclude_CO3006_everywhere": flag_enrolment(events, english_links[
            ~english_links.course_code.eq("CO3006")], "excluding"),
        "exclude_CH8071_everywhere": flag_enrolment(events, english_links[
            ~english_links.course_code.eq("CH8071")], "excluding"),
        "exclude_both_everywhere": flag_enrolment(events, english_links[
            ~english_links.course_code.isin(["CO3006", "CH8071"])], "excluding"),
        "own_department": flag_enrolment(events, english_links[
            english_links.department_code.eq(english_links.destination_opening)], "own_department"),
        "other_department": flag_enrolment(events, english_links[
            english_links.department_code.ne(english_links.destination_opening)], "other_department"),
    }
    events = events.assign(**outcomes)
    save("outcomes_by_post", events.groupby("post")[["any", *outcomes]].agg(["sum", "mean"]).reset_index())
    save("scope_models", [fit(events, FIXED, label, label) for label in outcomes])
    save("scope_by_course", events.groupby(["target", "post"])[["any", *outcomes]].mean().reset_index())
    counts = events.groupby(["target", "rel", "term_code"]).agg(n=("seq", "size"), any_english=("any", "sum"),
        start_next=("bit1", "sum")).reset_index()
    save("paths_by_event_time", counts)


def event_checks(events):
    def by_side(frame, name):
        return fit(eligible(frame), FIXED, name)

    nearest = events[events.rel.isin([-2, 0])].copy()
    raw = fit(eligible(nearest), [], "nearest_raw")
    rows = [raw, by_side(nearest, "nearest_adjusted")]
    pre = events[events.rel.lt(0)].assign(post=lambda frame: frame.rel.eq(-2).astype(int))
    rows.append(fit(eligible(pre), [], "earlier_mandarin_placebo_raw"))
    rows.append(by_side(pre, "earlier_mandarin_placebo_adjusted"))
    # Fix the denominator for all three checkpoints so changes reflect timing.
    timing = events.copy()
    for lag in (1, 2, 3):
        timing[f"first_{lag}"] = timing.seq.str[:lag].eq("0" * (lag - 1) + "1").astype(int)
        timing[f"by_{lag}"] = timing.seq.str[:lag].str.contains("1").astype(int)
    for label in [f"{prefix}_{lag}" for prefix in ("first", "by") for lag in (1, 2, 3)]:
        rows.append(fit(timing, FIXED, label, label))
    save("timing_models", rows)
    save("timing_counts", timing.groupby("post").agg(
        n=("seq", "size"), next1=("first_1", "sum"), next2=("first_2", "sum"), next3=("first_3", "sum")).reset_index())
    deletion = []
    for column in ("target", "opening"):
        for units in combinations(sorted(events[column].unique()), 2):
            subset = events[~events[column].isin(units)]
            estimate = fit(subset, FIXED, "+".join(units))
            deletion.append(dict(removed_kind=column, **estimate))
    save("leave_two_out", deletion)


def followup_bounds(all_events, main_events):
    """Bound ever participating by counting unknown follow-up separately from observed zeroes."""
    selected = all_events[all_events.role.eq("target")].copy()
    future = selected[["bit1", "bit2", "bit3"]]
    selected["complete"] = future.notna().all(axis=1)
    selected["minimum"] = future.eq(1).any(axis=1)
    selected["maximum"] = selected.minimum | ~selected.complete
    total = selected.groupby(["target", "post"]).agg(
        n=("target","size"), complete=("complete","sum"), minimum=("minimum","sum"), maximum=("maximum","sum"))
    save("followup_coverage", total.reset_index())
    scoped = total.loc[total.index.get_level_values("target").isin(main_events.target.unique())].copy()
    raw = scoped.groupby("post").sum()
    scoped["low"] = scoped.minimum / scoped.n
    scoped["high"] = scoped.maximum / scoped.n
    equal = scoped.groupby("post")[["low", "high"]].mean()
    normalized_raw = pd.DataFrame({"low": raw.minimum / raw.n, "high": raw.maximum / raw.n})
    rows = []
    for scheme, interval in [("enrolment_weighted", normalized_raw), ("course_equal", equal)]:
        rows.append(dict(scheme=scheme, pre_n=raw.loc[0,"n"], post_n=raw.loc[1,"n"],
                         pre_complete=raw.loc[0,"complete"], post_complete=raw.loc[1,"complete"],
                         pre_low=interval.loc[0,"low"], pre_high=interval.loc[0,"high"],
                         post_low=interval.loc[1,"low"], post_high=interval.loc[1,"high"],
                         difference_low=interval.loc[1,"low"]-interval.loc[0,"high"],
                         difference_high=interval.loc[1,"high"]-interval.loc[0,"low"]))
    save("followup_bounds", rows)


def main():
    all_events, english, enrolments, catalog = load(audit=True)
    events = eligible(construct(all_events)).reset_index(drop=True)
    print(f"Loaded {len(events)} starts from {events.target.nunique()} verified courses.", flush=True)
    english = english.rename(columns={"opening": "destination_opening"})
    event_checks(events)
    weighting_audit(events)
    followup_bounds(all_events, events)
    print("Saved timing and model-support summaries.", flush=True)
    pathways(events, english, enrolments, catalog)
    print(f"Saved destination and curriculum audit for {len(events)} starts.", flush=True)


if __name__ == "__main__":
    main()
