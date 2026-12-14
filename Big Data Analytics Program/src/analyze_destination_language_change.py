"""Measure participation in destination courses whose language changed at the same relative semester."""

import pandas as pd

from analyze_switch_paths import construct, eligible, fit, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, KEYS, flag_enrolment, link_windows, save


COURSE = ["opening", "course_code"]


def build_destination_status(events, catalog):
    options = catalog[catalog.professional & catalog.solo & catalog.attr.eq("選修") &
                      catalog.lang.isin(["英語", "國語", "部份英語"])].copy()
    options["english"] = options.lang.eq("英語")
    semesters = events[["target", "post", "order"]].drop_duplicates().merge(
        pd.DataFrame({"lag": [1, 2, 3]}), how="cross")
    semesters["follow_order"] = semesters.order + semesters.lag
    offered = semesters.merge(options[[*COURSE, "order", "english", "course_name"]].rename(
        columns={"order": "follow_order"}), on="follow_order")
    scope = ["target", "lag"]
    key = scope + COURSE
    history = offered.groupby(key + ["post"]).agg(
        semesters=("follow_order", "nunique"), all_english=("english", "all"),
        any_english=("english", "any")).unstack("post")
    required = semesters.groupby(scope + ["post"]).follow_order.nunique().unstack("post")
    same_name = offered.groupby(key).course_name.agg(lambda names: names.ne("").all() and names.nunique()==1)
    required = required.reindex(history.index.droplevel(COURSE))
    shared = (history[("semesters",0)].eq(required[0].to_numpy()) &
              history[("semesters",1)].eq(required[1].to_numpy()))
    a, b = history[("all_english",0)].eq(True), history[("all_english",1)].eq(True)
    no_a, no_b = history[("any_english",0)].eq(False), history[("any_english",1)].eq(False)
    change = pd.Series("other", index=history.index, name="status")
    change.loc[shared & same_name & no_a & b] = "strict_to_english"
    change.loc[shared & same_name & a & no_b] = "strict_from_english"
    change.loc[shared & same_name & a & b] = "stable_english"
    return change


def summarize(events, enrolments, catalog, sample):
    status = build_destination_status(events, catalog)
    chosen = link_windows(events, enrolments[enrolments.attr.eq("選修")], (1,2,3)).join(
        status, on=["target","lag",*COURSE], validate="many_to_one")
    if chosen.status.isna().any():
        raise ValueError("Every enrolled destination must occur in the matched timetable")
    # Tag each start once per category even if that student selects multiple sections.
    result = events.copy()
    outcomes = {}
    for label in ("strict_to_english","strict_from_english","stable_english","other"):
        slots = chosen[chosen.status.eq(label)]
        outcomes[f"{label}_any_language"] = flag_enrolment(events, slots, label)
        outcomes[f"{label}_english"] = flag_enrolment(events, slots[slots.teaching_language.eq("英語")], label)
    result = result.assign(**outcomes)
    english_columns = [column for column in outcomes if column.endswith("_english")]
    assert result[english_columns].max(axis=1).eq(result["any"]).all()
    assert result.loc[result.post.eq(0),"strict_to_english_english"].eq(0).all()
    assert result.loc[result.post.eq(1),"strict_from_english_english"].eq(0).all()
    counts = result.groupby("post")[list(outcomes)].sum()
    counts.insert(0,"starts",result.groupby("post").size())
    reports = []
    for outcome in ("strict_to_english_any_language","strict_to_english_english","stable_english_english"):
        reports.append(fit(result,FIXED,outcome,outcome))
    cases = chosen[chosen.status.eq("strict_to_english")].drop_duplicates(KEYS+["lag",*COURSE])
    case_table = cases.groupby(["target","lag",*COURSE,"post"]).size().rename("starts").reset_index()
    save(f"destination_language_transition_cases_{sample}",case_table)
    save(f"destination_language_transition_slots_{sample}",status.reset_index().groupby(
        ["target","lag","status"]).size().rename("slots").reset_index())
    return counts.reset_index().assign(sample=sample), pd.DataFrame(reports).assign(sample=sample)


def main():
    source, _, enrolments, catalog, _, roster = load(audit=True,include_roster=True)
    primary = eligible(construct(source)).reset_index(drop=True)
    broad = observed_followup(broad_followup_anchors(catalog,enrolments,roster),3)
    samples = [("primary",primary),("fixed_courses",eligible(broad[broad.target.isin(primary.target)])),
               ("broader",eligible(broad))]
    batches = [summarize(events.reset_index(drop=True),enrolments,catalog,label) for label,events in samples]
    save("destination_language_transition_counts",pd.concat([pair[0] for pair in batches],ignore_index=True))
    save("destination_language_transition_models",pd.concat([pair[1] for pair in batches],ignore_index=True))
    print("Saved language transitions holding destination course and relative semester fixed.",flush=True)


if __name__=="__main__":
    main()
