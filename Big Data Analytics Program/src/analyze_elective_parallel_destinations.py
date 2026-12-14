"""Check whether parallel destination sections provide comparable language options."""

import pandas as pd

from analyze_switch_paths import TERMS, construct, eligible, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import KEYS, flag_enrolment, link_windows, save


DEST_KEYS = ["opening","course_code","term_code","degree"]


def classify_menu(catalog):
    options = catalog[catalog.solo & catalog.professional & catalog.attr.eq("選修") &
                      catalog.lang.isin(["英語","國語","部份英語"]) & catalog.term_code.le("1142")].copy()
    catalog_languages = options.groupby(DEST_KEYS).agg(
        english=("lang",lambda x:x.eq("英語").any()),
        mandarin=("lang",lambda x:x.eq("國語").any()),
        same_name=("course_name",lambda x:x.ne("").all() and x.nunique()==1),
    )
    teacher_languages = options[options.teacher.ne("") & options.lang.isin(["英語","國語"])]
    same_teacher = (teacher_languages.groupby(DEST_KEYS+["teacher"]).lang.nunique().eq(2)
                    .groupby(level=list(range(len(DEST_KEYS)))).any())
    catalog_languages["teacher_parallel"] = same_teacher.reindex(catalog_languages.index,fill_value=False)
    catalog_languages["parallel"] = (catalog_languages.english & catalog_languages.mandarin &
                                      catalog_languages.same_name)
    return catalog_languages


def destination_links(events, registration, menus, catalog):
    elective = registration[registration.attr.eq("選修")].copy()
    links = link_windows(events,elective,(1,2,3))
    links = links.join(menus,on=DEST_KEYS,validate="many_to_one")
    if links.parallel.isna().any():
        raise ValueError("Destination selection is missing its offering metadata")
    options = catalog[catalog.solo & catalog.professional & catalog.attr.eq("選修") &
                      catalog.lang.isin(["英語","國語"]) & catalog.teacher.ne("")].copy()
    options["same_selected_teacher"] = options.groupby(DEST_KEYS+["teacher"]).lang.transform("nunique").eq(2)
    teacher_has_both = options.set_index("offering_id").same_selected_teacher
    links["same_selected_teacher"] = links.offering_id.map(teacher_has_both).eq(True)
    return links


def select_parallel(events, links, label):
    reports = []
    comparisons = links[links.parallel & links.teaching_language.isin(["英語","國語"])].copy()
    comparisons["took_english"] = comparisons.teaching_language.eq("英語")
    comparisons["took_mandarin"] = comparisons.teaching_language.eq("國語")
    for scope, data in [("all_degrees",comparisons),("bachelor",comparisons[comparisons.degree.eq("學士班")]),
                        ("same_selected_teacher",comparisons[comparisons.same_selected_teacher])]:
        flags = events.assign(
            any_parallel=flag_enrolment(events,data,"any_parallel"),
            parallel_english=flag_enrolment(events,data[data.took_english],"parallel_english"),
            parallel_mandarin=flag_enrolment(events,data[data.took_mandarin],"parallel_mandarin"),
        )
        for post, rows in flags.groupby("post"):
            reports.append(dict(sample=label,scope=scope,post=post,starts=len(rows),
                                any_parallel=int(rows.any_parallel.sum()),
                                parallel_english=int(rows.parallel_english.sum()),
                                parallel_mandarin=int(rows.parallel_mandarin.sum()),
                                both=int((rows.parallel_english*rows.parallel_mandarin).sum()),
                                distinct_students=rows.loc[rows.any_parallel.eq(1),"student_key"].nunique()))
    return pd.DataFrame(reports)


def paired_destinations(links):
    # One row per student-course anchor and choice situation. A student who takes
    # both languages for the same offering identity is not assigned a preference.
    both = links[links.parallel & links.teaching_language.isin(["英語","國語"])].copy()
    exact = KEYS+DEST_KEYS
    options = both.groupby(exact).agg(
        languages=("teaching_language","nunique"), english=("teaching_language",lambda x:x.eq("英語").any()),
        post=("post","first")).reset_index()
    options = options[options.languages.eq(1)]
    played = options.groupby(DEST_KEYS+["post"]).agg(n=("english","size"), picked_english=("english","sum")).reset_index()
    save("elective_parallel_choice_groups",played)
    columns = pd.MultiIndex.from_product([["n","picked_english"],[0,1]])
    paired = (played.pivot(index=DEST_KEYS,columns="post",values=["n","picked_english"])
              .reindex(columns=columns).fillna(0))
    usable = paired[paired[("n",0)].ge(3) & paired[("n",1)].ge(3)].copy()
    save("elective_parallel_exact_overlap",
         [{"choice_rows":len(options),"unique_choice_cells":len(paired),"paired_cells":len(usable),
           "mandarin_period_n":int(usable[("n",0)].sum()),"english_period_n":int(usable[("n",1)].sum())}])
    save("elective_parallel_top_choices",options.groupby(["course_code","post"]).agg(
        n=("english","size"),english=("english","sum")).reset_index().sort_values("n",ascending=False))


def local_opening_opportunity(events, menus, sample):
    home_menu = menus.reset_index().query("parallel and degree == '學士班'")
    home_menu = home_menu[["opening","term_code"]].drop_duplicates()
    opportunity = events[KEYS+["order","department_code"]].merge(
        pd.DataFrame({"lag":[1,2,3]}),how="cross")
    opportunity["term_code"] = (opportunity.order+opportunity.lag).map(dict(enumerate(TERMS)))
    matched = opportunity.merge(home_menu,left_on=["department_code","term_code"],
                                right_on=["opening","term_code"],how="inner")
    campus = opportunity[opportunity.term_code.isin(home_menu.term_code)]
    marked = events.assign(home_parallel=flag_enrolment(events,matched,"home_parallel"),
                           campus_parallel=flag_enrolment(events,campus,"campus_parallel"))
    return marked.groupby("post").agg(starts=("seq","size"),home_visible=("home_parallel","sum"),
                                    campus_visible=("campus_parallel","sum")).reset_index().assign(sample=sample)


def main():
    source, _, registration, catalog, _, broad_roster = load(audit=True,include_roster=True)
    menus = classify_menu(catalog)
    save("elective_parallel_catalog",menus.reset_index().groupby("degree").agg(
        settings=("parallel","size"),parallel=("parallel","sum"),same_teacher=("teacher_parallel","sum")).reset_index())
    main_events = eligible(construct(source)).reset_index(drop=True)
    broad = observed_followup(broad_followup_anchors(catalog,registration,broad_roster),3)
    counts, opportunities = [], []
    for label, scope in [("primary",main_events),("fixed_courses",eligible(broad[broad.target.isin(main_events.target)])),
                         ("broader",eligible(broad))]:
        events = scope.reset_index(drop=True)
        links = destination_links(events,registration,menus,catalog)
        counts.append(select_parallel(events,links,label))
        opportunities.append(local_opening_opportunity(events,menus,label))
        if label=="primary":
            paired_destinations(links)
    save("elective_parallel_participation",pd.concat(counts,ignore_index=True))
    save("elective_parallel_opportunity",pd.concat(opportunities,ignore_index=True))
    print("Saved parallel elective offerings and exact language-choice overlap.",flush=True)


if __name__=="__main__":
    main()
