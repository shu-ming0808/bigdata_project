"""Compare before/after pathways and the available courses behind them."""

import numpy as np
import pandas as pd

from analyze_switch_paths import ORDER, OUT, construct, eligible, fit, load
from audit_switch_pathways import FIXED, KEYS, flag_enrolment, link_windows, save
from elective_sequence_methods import hamming, weighted_pam, weighted_silhouette


def prior_and_later(events):
    previous = events.dropna(subset=["bit-2", "bit-1"]).copy()
    previous["prior"] = previous[["bit-2", "bit-1"]].max(axis=1).astype(int)
    previous["prior_sequence"] = previous["bit-2"].astype(int).astype(str) + previous["bit-1"].astype(int).astype(str)
    save("prior_coverage", events.assign(complete_previous=events[["bit-2", "bit-1"]].notna().all(axis=1))
         .groupby("post").complete_previous.agg(["size","sum"]).reset_index())
    save("prior_transitions", previous.groupby(["post","prior","any"]).size().rename("n").reset_index())
    save("prior_patterns", previous.groupby(["post","prior_sequence","seq"]).size().rename("n").reset_index())
    estimates = []
    for scope, name in [(previous, "both_prior_visible"), (previous[previous.prior.eq(0)], "neither_previous"),
                        (previous[previous.prior.eq(1)], "some_previous")]:
        estimates.append(fit(eligible(scope), FIXED, name))
    save("prior_models", estimates)


def place_of_study(events, english):
    choices = english.rename(columns={"opening":"destination_opening"})
    linked = link_windows(events, choices, (1,2,3))
    linked["same_department"] = linked.department_code.eq(linked.destination_opening)
    home = flag_enrolment(events, linked[linked.same_department], "own")
    outside = flag_enrolment(events, linked[~linked.same_department], "outside")
    routes = np.select([home.eq(1) & outside.eq(1), home.eq(1), outside.eq(1)],
                       ["both","home","outside"], default="none")
    save("department_routes", events.assign(route=routes).groupby(["post","route"]).size().rename("n").reset_index())
    save("department_routes_by_course", events.assign(route=routes).groupby(
        ["target","post","route"]).size().rename("n").reset_index())


def supply_diagnostics(events, english, catalog):
    # Match semester-specific visible offerings to the student's department at the anchor.
    # A catalog count represents a visible option, not an eligibility decision.
    prof = catalog[catalog.solo & catalog.professional & catalog.attr.eq("選修")]
    supply = prof[prof.lang.eq("英語") & prof.degree.eq("學士班")].groupby(
        ["term_code","opening"]).course_code.nunique().rename("visible_courses").reset_index()
    supply = supply.rename(columns={"opening":"department_code"})
    identity = events[KEYS + ["post","order","department_code","bit1","bit2","bit3","opening","term_code"]]
    times = pd.DataFrame({"lag":[1,2,3]})
    risk = identity.drop(columns="term_code").merge(times,how="cross")
    term_labels = dict(catalog[["order","term_code"]].drop_duplicates().itertuples(index=False,name=None))
    risk["term_code"] = (risk.order + risk.lag).map(term_labels)
    risk = risk.merge(supply,on=["term_code","department_code"],how="left",validate="many_to_one")
    risk["visible_courses"] = risk.visible_courses.fillna(0).astype(int)
    first = link_windows(events, english.rename(columns={"opening":"destination_opening"}), (1,2,3))
    first["is_home_bachelor"] = first.department_code.eq(first.destination_opening) & first.degree.eq("學士班")
    first["is_home_non_bachelor"] = first.department_code.eq(first.destination_opening) & ~first.degree.eq("學士班")
    first["is_outside"] = first.department_code.ne(first.destination_opening)
    first = first.groupby(KEYS + ["lag"])[["is_home_bachelor","is_home_non_bachelor","is_outside"]].max()
    risk = risk.join(first,on=KEYS+["lag"])
    flags = ["is_home_bachelor","is_home_non_bachelor","is_outside"]
    for flag in flags:
        risk[flag] = risk[flag].fillna(False).astype(int)
    risk["active"] = risk[flags].max(axis=1)
    expected = np.select([risk.lag.eq(1),risk.lag.eq(2)], [risk.bit1,risk.bit2],default=risk.bit3)
    if not np.array_equal(expected, risk.active):
        raise ValueError("Follow-up courses are inconsistent with the binary pathways")
    risk = risk.sort_values(KEYS+["lag"])
    previous = risk.groupby(KEYS).active.cumsum().sub(risk.active)
    risk = risk[previous.eq(0)].assign(has_supply=lambda frame:frame.visible_courses.gt(0))
    if ((risk.visible_courses.eq(0)) & risk.is_home_bachelor.eq(1)).any():
        raise ValueError("A selected home bachelor course is absent from the visible catalog")
    parts = risk.groupby(["post","lag","has_supply"]).agg(
        risk=("target","size"), first=("active","sum"),
        own_bachelor=("is_home_bachelor","sum"), own_other=("is_home_non_bachelor","sum"), outside=("is_outside","sum"))
    save("risk_visible_supply", parts.reset_index())
    comparable = risk.groupby(["post","opening","term_code","lag","has_supply"],dropna=False).size()
    shared = comparable.unstack("post",fill_value=0).reindex(columns=[0,1],fill_value=0)
    matched = shared[shared.gt(0).all(axis=1)]
    save("risk_calendar_overlap", [{"all_risk_rows":len(risk),"shared_groups":len(matched),
                                    "pre":matched[0].sum(),"post":matched[1].sum()}])


def exposure_bundle(events, enrolments):
    required = enrolments[enrolments.attr.eq("必修") & enrolments.teaching_language.eq("英語")]
    before_or_current = link_windows(events,required,(-2,-1,0))
    focal = before_or_current.course_code.eq(before_or_current.target) & before_or_current.opening.eq(
        before_or_current.target.map(events.drop_duplicates("target").set_index("target").opening))
    other = before_or_current[~focal]
    bundled = events.assign(
        other_current=flag_enrolment(events,other[other.lag.eq(0)],"current"),
        other_prior=flag_enrolment(events,other[other.lag.lt(0)],"prior"))
    save("bundled_exposure",bundled.groupby(["post","other_current","other_prior"]).agg(
        n=("target","size"),later_elective=("any","sum")).reset_index())
    save("bundled_exposure_by_course",bundled.groupby(["target","post"]).agg(
        n=("target","size"),current=("other_current","sum"),prior=("other_prior","sum")).reset_index())
    # Current co-exposure can itself be part of a reform, so this is a different restriction, not adjustment for a baseline confounder.
    save("bundled_models",[fit(eligible(bundled[bundled.other_current.eq(0)]),FIXED,"no_concurrent_english_required"),
                           fit(eligible(bundled[bundled.other_prior.eq(0)]),FIXED,"no_prior_english_required")])


def parallel_courses(catalog, enrolments):
    """Find independent future study candidates using catalog attributes, before comparing their outcomes."""
    section_keys = ["opening","course_code","course_name","term_code"]
    base = catalog[catalog.solo & catalog.professional & catalog.attr.eq("必修") &
                   catalog.degree.eq("學士班") & catalog.lang.isin(["英語","國語"]) & catalog.term_code.le("1142")]
    cross = base.groupby(section_keys).agg(
        both=("lang","nunique"), instructor_present=("teacher",lambda names:names.ne("").all()))
    cross = cross[cross.both.eq(2) & cross.instructor_present].reset_index()[section_keys]
    teacher_lang = base.merge(cross,on=section_keys).groupby(section_keys+["teacher"]).lang.nunique()
    same_teacher = teacher_lang.eq(2).groupby(level=list(range(len(section_keys)))).any()
    cross = cross.merge(same_teacher.rename("teacher_both_languages"),on=section_keys,validate="one_to_one")
    enrolled = enrolments[enrolments.attr.eq("必修") & enrolments.degree.eq("學士班")].merge(
        cross.drop(columns=["course_name","teacher_both_languages"]),on=["opening","course_code","term_code"])
    index_keys=["opening","course_code","term_code"]
    both_languages = enrolled.groupby(index_keys+["student_key"]).teaching_language.transform("nunique").gt(1)
    enrolled = enrolled[~both_languages]
    sizes = enrolled.groupby(index_keys+["teaching_language"]).student_key.nunique().unstack(fill_value=0)
    sizes = sizes.reindex(columns=["國語","英語"],fill_value=0).rename(columns={"國語":"mandarin_n","英語":"english_n"})
    cross = cross.merge(sizes,on=index_keys,how="left",validate="one_to_one").fillna({"mandarin_n":0,"english_n":0})
    save("parallel_required_courses",cross.sort_values(["teacher_both_languages","course_code","term_code"],
                                                         ascending=[False,True,True]))
    parallel_rows = base.merge(cross[section_keys],on=section_keys)
    repeated = parallel_rows.groupby(section_keys+["teacher"]).lang.transform("nunique")
    same_teacher_sections = parallel_rows.loc[repeated.eq(2), section_keys+["teacher","offering_id"]]
    aligned = enrolled.merge(same_teacher_sections.drop(columns="course_name"),
                             on=index_keys+["offering_id"],validate="many_to_one")
    # Count by teacher inside each course and term; unnamed groups avoid exporting identity.
    teacher_counts = aligned.groupby(index_keys+["teacher","teaching_language"]).student_key.nunique().unstack(fill_value=0)
    teacher_counts = teacher_counts.reindex(columns=["國語","英語"],fill_value=0).reset_index()
    teacher_counts["teacher_group"] = teacher_counts.groupby(index_keys).cumcount()+1
    teacher_counts = teacher_counts.drop(columns="teacher").rename(columns={"國語":"mandarin_n","英語":"english_n"})
    save("parallel_same_teacher",teacher_counts)
    # With a three-semester horizon ending at 1142, the final possible index term is 1131.
    ready = cross[cross.mandarin_n.ge(20) & cross.english_n.ge(20)]
    summary = []
    for label, scoped in [("all_parallel",cross), ("at_least_20_each",ready)]:
        summary.append(dict(scope=label,course_terms=len(scoped),course_count=scoped[["opening","course_code"]]
                            .drop_duplicates().shape[0],early_enough=scoped.term_code.le("1131").sum(),
                            early_same_teacher=(scoped.term_code.le("1131") & scoped.teacher_both_languages).sum()))
    save("parallel_readiness",summary)
    overlap = ready[ready.term_code.le("1131")]
    teachers = parallel_rows.merge(overlap[section_keys],on=section_keys)
    counts = teachers.groupby(["opening","course_code","course_name","teacher"]).agg(
        terms=("term_code","nunique"), languages=("lang","nunique"))
    switching = counts[counts.languages.eq(2)].groupby(level=[0,1,2]).size().rename("bilingual_teachers")
    repetitions = (overlap.groupby(["opening","course_code","course_name"]).term_code.nunique().rename("parallel_terms")
        .to_frame().join(switching).fillna({"bilingual_teachers":0}).astype(int).reset_index())
    save("parallel_early_repeated",repetitions.sort_values(["parallel_terms","course_code"],ascending=[False,True]))
    return overlap


def crossing_teacher_check(early, catalog, enrolments, roster):
    """Check support for teacher and term adjustment, without claiming a causal design."""
    course = "EG1001"
    periods = early.loc[early.course_code.eq(course),"term_code"]
    matching = catalog[catalog.course_code.eq(course) & catalog.opening.eq("3000") &
                       catalog.term_code.isin(periods) & catalog.solo & catalog.attr.eq("必修") &
                       catalog.degree.eq("學士班") & catalog.lang.isin(["英語","國語"])]
    # Only keep first observed selection of this exact course and exclude ambiguous or concurrent sections.
    all_first = enrolments[enrolments.course_code.eq(course) & enrolments.opening.eq("3000")]
    first = all_first[all_first.term_code.eq(all_first.groupby("student_key").term_code.transform("min"))]
    first = first[~first.duplicated("student_key",keep=False)]
    current = first.merge(matching[["offering_id","order","teacher"]],on="offering_id",validate="many_to_one")
    obs = roster.set_index(["student_key","order"])
    for lag in (-1,1,2,3):
        ids = pd.MultiIndex.from_arrays([current.student_key,current.order+lag])
        current[f"at_{lag}"] = obs.active.reindex(ids).to_numpy()
    starts = current.merge(roster[["student_key","term_code","position","department_code"]],
                           on=["student_key","term_code"],validate="one_to_one")
    sample = starts.dropna(subset=["at_1","at_2","at_3"]).copy()
    sample["after"] = sample[["at_1","at_2","at_3"]].max(axis=1)
    sample["prior"] = sample["at_-1"].fillna(-1)
    sample["english"] = sample.teaching_language.eq("英語").astype(int)
    teacher_n = sample.groupby("teacher").english.nunique()
    sample["teacher_switches"] = sample.teacher.map(teacher_n).eq(2)
    summary = sample.groupby(["term_code","teaching_language"]).agg(
        n=("after","size"), later=("after","sum"),
        prior=("prior",lambda x:x.eq(1).sum()), prior_observed=("prior",lambda x:x.ge(0).sum()),
        switching_teacher=("teacher_switches","sum")).reset_index()
    save("engineering_parallel_groups",summary)
    contrasts = []
    b = sample.english.to_numpy(dtype=float)
    for label, columns in [("raw", []), ("term_and_stage",["term_code","position","department_code","prior"]),
                           ("add_teacher",["term_code","position","department_code","prior","teacher"])]:
        dummies = (pd.get_dummies(sample[columns].astype(str),drop_first=True,dtype=float)
                   if columns else np.empty((len(sample),0)))
        design = np.column_stack([np.ones(len(sample)),dummies])
        residual = b - design @ np.linalg.lstsq(design,b,rcond=None)[0]
        info = residual @ residual
        if info < 1e-8:
            contrasts.append(dict(model=label, n=len(sample), information=info, adjusted_pp=np.nan))
            continue
        estimate = 100 * (residual @ sample.after)/info
        share = residual[sample.teacher_switches.to_numpy()] @ residual[sample.teacher_switches.to_numpy()] / info
        contrasts.append(dict(model=label,n=len(sample), information=info, adjusted_pp=estimate,
                              information_from_switching_teacher=share))
    save("engineering_parallel_diagnostics",contrasts)


def late_parallel_followup(catalog, enrolments, roster, broad_roster):
    # The recent same-teacher cases cannot yet support three semesters. Audit shorter windows explicitly.
    offering = catalog[catalog.opening.eq("2001") & catalog.solo & catalog.attr.eq("必修") &
                       catalog.degree.eq("學士班") & catalog.lang.isin(["英語","國語"]) &
                       ((catalog.course_code.eq("MA1001") & catalog.term_code.eq("1141")) |
                        (catalog.course_code.eq("MA1002") & catalog.term_code.eq("1142")))]
    keys = ["course_code","term_code","teacher"]
    offering = offering[offering.groupby(keys).lang.transform("nunique").eq(2)]
    selection = enrolments.merge(offering[["offering_id","order","teacher"]],on="offering_id",validate="many_to_one")
    selection = selection[~selection.duplicated(["student_key","course_code","term_code"],keep=False)].copy()
    reports = []
    for label, records in [("eight_terms",roster),("visible_term",broad_roster)]:
        known = records.set_index(["student_key","order"]).active
        for lag in (-1,0,1,2,3):
            positions = pd.MultiIndex.from_arrays([selection.student_key,selection.order+lag])
            raw = known.reindex(positions)
            selection[f"visible_{lag}"] = raw.notna().to_numpy()
            selection[f"active_{lag}"] = raw.fillna(0).astype(int).to_numpy()
        lookup = {"n":("student_key","size")}
        lookup.update({f"visible_{lag}":(f"visible_{lag}","sum") for lag in (-1,0,1,2,3)})
        lookup.update({f"active_{lag}":(f"active_{lag}","sum") for lag in (-1,0,1,2,3)})
        reports.append(selection.groupby(["course_code","term_code","teaching_language"])
                       .agg(**lookup).reset_index().assign(scope=label))
    save("late_parallel_followup",pd.concat(reports,ignore_index=True))


def sequence_sensitivity(events):
    """Show how the no-participation trajectory and time-sensitive distance affect typologies."""
    def edit_distance(left, right):
        # Moving a participation by one semester costs two half-point edits.
        previous = np.arange(len(right)+1)*0.5
        for i, a in enumerate(left, 1):
            current = [i*0.5]
            for j, b in enumerate(right, 1):
                current.append(min(previous[j]+0.5,current[-1]+0.5,previous[j-1]+int(a!=b)))
            previous = current
        return previous[-1]

    quality, membership = [], []
    for sample_name, sample in [("all",events),("participants",events[events["any"].eq(1)])]:
        frequency = sample.seq.value_counts().sort_index()
        patterns = frequency.index.tolist()
        weights = frequency.to_numpy()
        distances = {
            "hamming":hamming(patterns),
            "edit":np.array([[edit_distance(left,right) for right in patterns] for left in patterns])
        }
        for label,distance in distances.items():
            for groups in (2,3,4,5):
                medoids, code, cost = weighted_pam(distance,weights,groups)
                minimum = np.bincount(code,weights=weights).min()/weights.sum()
                silhouette = weighted_silhouette(distance,weights,code)
                quality.append(dict(sample=sample_name,distance=label,groups=groups,silhouette=silhouette,
                                    minimum=minimum, cost=cost,
                                    representatives="|".join(patterns[i] for i in medoids)))
                membership.extend(dict(sample=sample_name,distance=label,groups=groups,pattern=pattern,
                                       representative=patterns[medoids[cluster]]) for pattern,cluster in zip(patterns,code))
    save("sequence_sensitivity",quality)
    save("sequence_assignments",membership)
    composition = events[events["any"].eq(1)].copy()
    composition["first"] = composition.seq.str.find("1")+1
    composition["one_term"] = composition.seq.str.count("1").eq(1)
    save("participant_route_summary",composition.groupby(["post","first","one_term"]).size().rename("n").reset_index())


def broad_followup_anchors(catalog, enrolments, broad_roster, *, max_followup=3):
    """Construct course starts without requiring eight consecutive visible terms."""
    candidates = pd.read_csv(OUT/"study_courses.csv",dtype=str).rename(columns={"department":"dept_name"})
    candidates["switch"] = candidates.first_english_term.map(ORDER)
    anchors = enrolments.merge(catalog[["offering_id","course_name","dept_name","order","lang"]],
                               on="offering_id",validate="many_to_one").merge(
        candidates[["course_code","course_name","dept_name","switch","first_english_term"]],
        on=["course_code","course_name","dept_name"],validate="many_to_one")
    anchor_keys = ["student_key","opening","course_code"]
    anchors = anchors[anchors.order.eq(anchors.groupby(anchor_keys).order.transform("min"))]
    anchors = anchors[~anchors.duplicated(anchor_keys,keep=False)].copy()
    anchors["rel"] = anchors.order-anchors.switch
    anchors = anchors[anchors.rel.isin([-4,-2,0,2]) &
                      anchors.lang.eq(np.where(anchors.rel.ge(0),"英語","國語"))].copy()
    anchors["target"] = anchors.course_code
    anchors["post"] = anchors.rel.ge(0).astype(int)
    first_seen = broad_roster.groupby("student_key").order.min()
    anchors["position"] = anchors.order-anchors.student_key.map(first_seen)+1
    anchors = anchors.merge(broad_roster[["student_key","term_code","department_code"]],
                            on=["student_key","term_code"],validate="many_to_one")
    anchors["home"] = anchors.department_code.eq(anchors.opening).astype(int)
    lookup = broad_roster.set_index(["student_key","order"]).active
    for lag in (-1,*range(1,max_followup+1)):
        key = pd.MultiIndex.from_arrays([anchors.student_key,anchors.order+lag])
        anchors[f"bit{lag}"] = lookup.reindex(key).to_numpy()
    return anchors


def observed_followup(anchors, horizon):
    observed = anchors.dropna(subset=[f"bit{i}" for i in range(1,horizon+1)]).copy()
    observed["baseline"] = observed["bit-1"].fillna(-1).astype(int)
    observed["seq"] = observed[[f"bit{i}" for i in range(1,horizon+1)]].astype(int).astype(str).agg("".join,axis=1)
    observed["any"] = observed.seq.str.contains("1").astype(int)
    return observed


def broaden_followup(catalog, enrolments, broad_roster, original):
    """Measure sensitivity to requiring eight complete terms before an event can enter the study."""
    anchors = broad_followup_anchors(catalog,enrolments,broad_roster)
    estimates, counts, overlap_rows = [], [], []
    main_index = original.set_index(KEYS).index
    for h in (1,2,3):
        scope = observed_followup(anchors,h)
        for label, data in [("same_ten",scope[scope.target.isin(original.target.unique())]),("all_eligible",scope)]:
            data = eligible(data)
            model = fit(data,FIXED,f"{label}_{h}")
            estimates.append(model)
            view = data.groupby("post").agg(n=("any","size"),selected=("any","sum")).reset_index()
            counts.append(view.assign(scope=label,horizon=h))
            if h==3 and label=="same_ten":
                shared = data.set_index(KEYS).index.isin(main_index)
                comparison = data.assign(in_main=shared)
                overlap_rows.append(comparison.groupby(["post","in_main"]).agg(
                    n=("target","size"),selected=("any","sum")).reset_index())
                original_outcome = original.set_index(KEYS).loc[comparison[shared].set_index(KEYS).index,"any"]
                if not np.array_equal(original_outcome.to_numpy(),comparison.loc[shared,"any"].to_numpy()):
                    raise ValueError("Shared starts must retain the same outcome")
    save("broad_coverage",pd.concat(counts,ignore_index=True))
    save("broad_models",estimates)
    save("broad_overlap",pd.concat(overlap_rows,ignore_index=True))


def menu_turnover(events, english, catalogue):
    """Separate destination change from changes in which courses are visibly available."""
    keys = ["opening","course_code"]
    prof = catalogue[catalogue.solo & catalogue.professional & catalogue.attr.eq("選修") &
                     catalogue.lang.isin(["國語","英語","部份英語"])]
    prof = prof.assign(english=prof.lang.eq("英語"))
    offered = {int(term): (set(map(tuple,rows[keys].to_numpy())),
                           set(map(tuple,rows.loc[rows.english,keys].to_numpy())))
               for term, rows in prof.groupby("order")}
    starts = events[KEYS+["order","post"]].copy()
    actual = link_windows(events,english.rename(columns={"opening":"destination_opening"}),(1,2,3))
    menus = []
    for (target,post), group in starts.groupby(["target","post"]):
        terms = set(group.order) | set(group.order+1) | set(group.order+2)
        terms = {t+1 for t in terms}
        all_codes = set().union(*(offered[t][0] for t in terms if t in offered))
        english_codes = set().union(*(offered[t][1] for t in terms if t in offered))
        menus.append(dict(target=target,post=post,all_codes=all_codes,english_codes=english_codes))
    ref = {(row["target"],row["post"]):row for row in menus}
    audit = []
    for target in sorted(starts.target.unique()):
        before, after = ref[(target,0)], ref[(target,1)]
        common = before["english_codes"] & after["english_codes"]
        audit.append(dict(target=target, english_before=len(before["english_codes"]),
                          english_after=len(after["english_codes"]), common_english=len(common),
                          english_jaccard=len(common)/len(before["english_codes"] | after["english_codes"])))
    save("menu_turnover",audit)
    analysis = events.copy()
    first_links = actual[actual.lag.eq(actual.groupby(KEYS).lag.transform("min"))].copy()
    first_links["vote"] = 1/first_links.groupby(KEYS).lag.transform("size")
    for label, predicate in [
        ("shared_english", lambda key, refmenu:key in refmenu["english_codes"]),
        ("changed_language", lambda key, refmenu:key in refmenu["all_codes"] and key not in refmenu["english_codes"]),
        ("no_equivalent_code", lambda key, refmenu:key not in refmenu["all_codes"])]:
        hits = [predicate((row.destination_opening,row.course_code),ref[(row.target,1-row.post)])
                for row in actual.itertuples(index=False)]
        analysis[label] = flag_enrolment(events,actual.loc[hits],label)
        first_hits = [predicate((row.destination_opening,row.course_code),ref[(row.target,1-row.post)])
                      for row in first_links.itertuples(index=False)]
        votes = first_links.loc[first_hits].groupby(KEYS).vote.sum()
        analysis[f"first_{label}"] = votes.reindex(analysis.set_index(KEYS).index,fill_value=0).to_numpy()
    flags = ["shared_english","changed_language","no_equivalent_code"]
    assert analysis[flags].max(axis=1).eq(analysis["any"]).all()
    save("menu_pathway_components",analysis.groupby("post")[flags].sum().reset_index())
    save("menu_pathway_models",[fit(analysis,FIXED,label,label) for label in flags])
    entry_flags = [f"first_{flag}" for flag in flags]
    assert np.allclose(analysis[entry_flags].sum(axis=1),analysis["any"])
    totals = analysis.groupby("post")[["any",*entry_flags]].sum().reset_index()
    save("menu_first_vote_components",totals)
    models = [fit(analysis,FIXED,label,label) for label in entry_flags]
    assert np.isclose(sum(model["pp"] for model in models),fit(analysis,FIXED,"any")["pp"])
    save("menu_first_vote_models",models)


def main():
    all_events, english, enrolments, catalog, roster, broad_roster = load(audit=True,include_roster=True)
    events = eligible(construct(all_events)).reset_index(drop=True)
    print(f"Verified {len(events)} starts; beginning transition checks.",flush=True)
    prior_and_later(events)
    place_of_study(events,english)
    supply_diagnostics(events,english,catalog)
    exposure_bundle(events,enrolments)
    early = parallel_courses(catalog,enrolments)
    crossing_teacher_check(early,catalog,enrolments,roster)
    late_parallel_followup(catalog,enrolments,roster,broad_roster)
    sequence_sensitivity(events)
    broaden_followup(catalog,enrolments,broad_roster,events)
    menu_turnover(events,english,catalog)
    print("Saved transitions, supply, concurrent exposure and parallel-course feasibility.",flush=True)


if __name__ == "__main__":
    main()
