"""Compare the volume and language composition of professional elective pathways."""

import numpy as np
import pandas as pd

from analyze_switch_paths import construct, eligible, fit, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, KEYS, link_windows, save

LANGUAGES = {"english":"英語","mandarin":"國語","partial":"部份英語"}


def course_volumes(events, registration, *, retained_only=False):
    elective = registration[registration.attr.eq("選修")].copy()
    if retained_only:
        elective = elective[~elective.allocation_label.eq("停修") &
                            ~elective.registration_label.isin(["停修","未到"])]
    links = link_windows(events,elective,(1,2,3))
    # A staged or repeated registration for a single section remains one enrolment.
    links = links.drop_duplicates(KEYS+["term_code","offering_id"])
    links["usable_credit"] = links.credits_num.where(links.credits_num.between(0,50))
    credit_missing = links.usable_credit.isna().groupby([links.student_key,links.target]).any()
    lookup = events.set_index(KEYS).index
    rows = pd.DataFrame(index=events.index)
    rows["credit_known"] = ~credit_missing.reindex(lookup,fill_value=False).to_numpy()
    for name, language in LANGUAGES.items():
        scope = links[links.teaching_language.eq(language)]
        counts = scope.groupby(KEYS).size().reindex(lookup,fill_value=0)
        credits = scope.groupby(KEYS).usable_credit.sum().reindex(lookup,fill_value=0)
        rows[f"{name}_count"] = counts.to_numpy()
        rows[f"{name}_credits"] = np.where(rows.credit_known,credits.to_numpy(),np.nan)
    rows["all_count"] = rows[[f"{name}_count" for name in LANGUAGES]].sum(axis=1)
    rows["all_credits"] = rows[[f"{name}_credits" for name in LANGUAGES]].sum(axis=1,min_count=len(LANGUAGES))
    rows["english_any"] = rows.english_count.gt(0).astype(int)
    rows["mandarin_any"] = rows.mandarin_count.gt(0).astype(int)
    rows["either_any"] = rows[["english_any","mandarin_any"]].max(axis=1)
    rows["both"] = rows.english_any*rows.mandarin_any
    rows["english_only"] = rows.english_any-rows.both
    rows["mandarin_only"] = rows.mandarin_any-rows.both
    rows["neither"] = 1-rows.either_any
    if not retained_only and not rows.english_any.eq(events["any"]).all():
        raise ValueError("Elective enrolment volumes must match binary English participation")
    return events.join(rows)


def verify_language_totals(volumes):
    total = volumes.groupby("post").agg(starts=("seq","size"),credit_known=("credit_known","sum"))
    measures=[f"{field}_{kind}" for kind in ("count","credits") for field in (*LANGUAGES,"all")]
    means=volumes.groupby("post")[measures].mean()
    save("elective_workload_descriptive",total.join(means).reset_index())
    composition=["english_only","mandarin_only","both","neither"]
    if not volumes[composition].sum(axis=1).eq(1).all():
        raise ValueError("Each student-course start must have one language composition")
    save("elective_workload_mixing",volumes.groupby("post")[composition].sum().reset_index())


def discrete_contrasts(volumes, label):
    estimates = []
    for endpoint in ["count","credits"]:
        sample = eligible(volumes[volumes.credit_known]) if endpoint=="credits" else volumes
        rows = []
        for field in (*LANGUAGES,"all"):
            outcome = f"{field}_{endpoint}"
            model = fit(sample,FIXED,outcome,outcome)
            if model["estimable"]:
                for bound in ("pp","low","high"):
                    model[bound] /= 100
                model["unit"] = f"{endpoint} per start"
            rows.append(model)
        if all(row["estimable"] for row in rows) and not np.isclose(sum(row["pp"] for row in rows[:-1]),rows[-1]["pp"]):
            raise ValueError("Language-specific volumes must add up to total volume")
        estimates.extend(rows)
    for endpoint in ["english_only","mandarin_only","both","neither"]:
        estimates.append(fit(volumes,FIXED,endpoint,endpoint))
    return pd.DataFrame(estimates).assign(sample=label)


def compare_same_term_mixing(events, registration):
    """Determine whether two-language participation happened in the same semester."""
    links = link_windows(events,registration[registration.attr.eq("選修")],(1,2,3))
    links = links[links.teaching_language.isin(["英語","國語"])]
    combo = links.groupby(KEYS+["lag"]).teaching_language.nunique().ge(2)
    any_same_term = combo.groupby(KEYS).max().reindex(events.set_index(KEYS).index,fill_value=False)
    tagged = events.assign(both_same=any_same_term.to_numpy().astype(int))
    tagged["both_separate"] = tagged.both-tagged.both_same
    if tagged.both_separate.lt(0).any():
        raise ValueError("Simultaneous two-language participation is a subset of ever mixing")
    save("elective_workload_mixing_schedule",tagged.groupby("post").agg(
        n=("seq","size"),same_term=("both_same","sum"),separate_terms=("both_separate","sum")).reset_index())
    estimates = [fit(tagged,FIXED,change,change) for change in ["both","both_same","both_separate"]]
    assert np.isclose(estimates[0]["pp"],estimates[1]["pp"]+estimates[2]["pp"])
    save("elective_workload_mixing_schedule_models",estimates)


def main():
    source, _, registration, catalog, _, roster = load(audit=True,include_roster=True)
    main_sample = eligible(construct(source)).reset_index(drop=True)
    print(f"Verified {len(main_sample)} primary starts.",flush=True)
    original = course_volumes(main_sample,registration)
    verify_language_totals(original)
    compare_same_term_mixing(original,registration)
    volumes = original.groupby(["target","post"])[["english_count","mandarin_count","all_count"]].mean()
    save("elective_workload_by_course",volumes.reset_index())
    broader = observed_followup(broad_followup_anchors(catalog,registration,roster),3)
    estimates = []
    for label,sample in [("primary",original),("without_withdrawals",course_volumes(main_sample,registration,retained_only=True)),
                         ("fixed_courses",course_volumes(eligible(broader[broader.target.isin(main_sample.target)]),registration)),
                         ("broader",course_volumes(eligible(broader),registration))]:
        estimates.append(discrete_contrasts(sample,label))
    save("elective_workload_models",pd.concat(estimates,ignore_index=True))
    print("Saved enrolment counts, credit volumes and curriculum sensitivity.",flush=True)


if __name__=="__main__":
    main()
