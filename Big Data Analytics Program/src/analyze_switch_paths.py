"""Link verified course language changes to subsequent professional elective paths. Aggregate exports only."""
import argparse
import json

import numpy as np
import pandas as pd
from scipy.stats import t as t_dist

from english_taught_analysis import HERE, DEFAULT_MYSQL, TERMS, frame, read_sources, prepare
from elective_sequence_methods import hamming, weighted_pam, weighted_silhouette
from sequential_pattern_methods import prefixspan, support_counts

OUT = HERE / "outputs/language_switch_pathways"
ORDER = {term: j for j, term in enumerate(TERMS)}
CHECKS = {"CH1012": "CH2010", "CH2002": "CH2010", "EC2003": "EC2005"}
DESTINATIONS = {"CO3004": "CO3006", "CH2006": "CH8071", "EC2003": "EC3008"}


def save(name, df):
    df.to_csv(OUT / (name + ".csv"), index=False, encoding="utf-8-sig")


def load(*, audit=False, include_roster=False, provisional_followup=False):
    args = argparse.Namespace(mysql=DEFAULT_MYSQL, login_path="codex-local",
                              database="ncu_course_flow_1150012", department_rules=HERE/"undergraduate_department_rules.json")
    meta = frame(args.mysql, args.login_path, args.database, """
        SELECT o.offering_id,o.term_code,o.department_code opening,o.department_name dept_name,
               o.course_code,o.course_name,o.course_attribute_raw attr,o.teaching_language_raw lang,
               r.instructor_count,r.instructors teacher,r.degree_level_name degree,l.english_level
        FROM course_offerings o JOIN course_offering_raw r ON r.offering_row_id=o.offering_id
        LEFT JOIN offering_english_level l ON l.offering_id=o.offering_id
        WHERE o.term_code BETWEEN '1051' AND '1151' AND o.offering_status_raw='正常'
    """).fillna("")
    meta["offering_id"] = meta.offering_id.astype(int)
    meta["order"] = meta.term_code.map(ORDER)
    meta["solo"] = meta.instructor_count.str.strip().eq("1")
    meta["professional"] = (~meta.course_code.str.startswith(("CC","GS","LN")) &
        ~meta.course_name.str.contains("大一英文|進修英文|TOEIC|英文能力鑑定|英語能力鑑定") &
        ~meta.english_level.isin(["beginner","intermediate","advanced"]))
    catalog = pd.read_csv(OUT/"study_courses.csv", dtype=str)
    courses = []
    for c in catalog.itertuples():
        g = meta[(meta.dept_name == c.department) & (meta.course_code == c.course_code)]
        switch = ORDER[c.first_english_term]
        same = g[g.term_code.str[-1].eq(c.first_english_term[-1])]
        before, after = same[same.order < switch], same[same.order >= switch]
        if (g.opening.nunique()!=1 or not g.course_name.eq(c.course_name).all() or
            not g.attr.str.contains("必修").all() or not g.degree.eq("學士班").all() or
            min(before.order.nunique(),after.order.nunique())<2 or
            not before.lang.eq("國語").all() or not after.lang.eq("英語").all() or after.order.min()!=switch):
            raise ValueError(f"Offering history does not verify {c.course_code}")
        courses.append(dict(opening=g.opening.iloc[0],course=c.course_code,name=c.course_name,switch=switch,
                          event=c.first_english_term,role="target",target=c.course_code))
        if c.course_code in CHECKS:
            control=CHECKS[c.course_code]
            hist=meta[(meta.opening==g.opening.iloc[0]) & (meta.course_code==control)]
            if hist.empty or not hist.lang.eq("國語").all() or not hist.attr.str.contains("必修").all():
                raise ValueError(f"Comparison history does not verify {control}")
            courses.append(dict(opening=g.opening.iloc[0],course=control,name=hist.course_name.iloc[0],switch=switch,
                                event=c.first_english_term,role="comparison",target=c.course_code))
    courses=pd.DataFrame(courses)
    mapping, st, offerings, raw = read_sources(args)
    roster, _, attempts = prepare(mapping,st,offerings,raw,degree_scope="observed_undergraduate",exclude_english_major=False)
    del raw, _, offerings
    audit_end = "1151" if provisional_followup else "1142"
    roster=roster[roster.term_code.le(audit_end)].copy()
    roster["order"]=roster.term_code.map(ORDER)
    if include_roster:
        broad_roster = roster[["student_key","term_code","order","department_code"]].copy()
    roster = roster[roster.term_code.le("1142")].copy()
    roster["position"]=roster.order-roster.groupby("student_key").order.transform("min")+1
    roster=roster[roster.position.le(8)].copy()
    sizes=roster.groupby("student_key").size()
    roster=roster[roster.student_key.isin(sizes[sizes.eq(8)].index)]
    att=attempts[attempts.selected & attempts.term_code.le(audit_end)].merge(
        meta[["offering_id","solo","professional","attr","degree","teacher","opening"]],on="offering_id",validate="many_to_one")
    del attempts
    valid=att[att.solo & att.professional]
    unknown=valid[~valid.teaching_language.isin(["英語","部份英語","國語"]) |
                  (valid.teaching_language.eq("英語") & ~valid.attr.isin(["必修","選修"]))]
    bad=unknown.merge(roster[["student_key","term_code"]],on=["student_key","term_code"]).student_key
    roster=roster[~roster.student_key.isin(bad)]
    roster=roster[~roster.student_key.isin(roster.loc[roster.department_code.eq("1002"),"student_key"])]
    elect=valid[valid.attr.eq("選修") & valid.teaching_language.eq("英語") & valid.target]
    keys=["student_key","term_code"]
    roster=roster.merge(elect.groupby(keys).size().rename("courses"),on=keys,how="left",validate="one_to_one")
    roster["active"]=roster.courses.fillna(0).gt(0).astype(int)
    # Parallel outcome with the same rules except for language; students can take both.
    mandarin=valid[valid.attr.eq("選修") & valid.teaching_language.eq("國語") & valid.target]
    roster=roster.merge(mandarin.groupby(keys).size().rename("mandarin"),on=keys,how="left",validate="one_to_one")
    roster["mandarin"]=roster.mandarin.fillna(0).gt(0).astype(int)
    offers=meta[meta.solo & meta.professional & meta.attr.eq("選修") & meta.lang.eq("英語") & meta.degree.eq("學士班")]
    supply=offers.groupby(["opening","term_code"]).size().rename("supply")
    roster=roster.merge(supply,left_on=["department_code","term_code"],right_index=True,how="left",validate="many_to_one")
    roster["supply"]=roster.supply.fillna(0)
    seq=roster.pivot(index="student_key",columns="position",values="active")
    seq=seq.astype(str).agg("".join,axis=1)
    official=pd.read_csv(HERE/"outputs/elective_sequences_non_english_major/all_elective_patterns.csv",dtype={"pattern":str})
    if seq.value_counts().to_dict()!=dict(zip(official.pattern,official.n)):
        raise ValueError("Parent binary trajectories differ from the verified eight-term study")
    att=att.drop(columns="target").rename(columns={"course_code":"course"})
    # Supplementary reference: first observed enrolment in a consistently Mandarin
    # undergraduate required course, offered by the student's own department.
    ref_check=meta.assign(ok=meta.lang.eq("國語") & meta.degree.eq("學士班") &
                              meta.attr.str.contains("必修") & meta.professional)
    stable=ref_check.groupby(["opening","course_code"]).agg(ok=("ok","all"),names=("course_name","nunique"),
                                                              terms=("order","nunique")).reset_index()
    stable=stable[stable.ok & stable.names.eq(1) & stable.terms.ge(4)].rename(columns={"course_code":"course"})
    peers=att.merge(stable[["opening","course"]],on=["opening","course"])
    peers=peers[peers.opening.eq(peers.department_code)].copy()
    pkeys=["student_key","opening","course"]
    peers=peers[peers.term_code.eq(peers.groupby(pkeys).term_code.transform("min"))]
    peers=peers[peers.solo & ~peers.duplicated(pkeys,keep=False)]
    peers=peers[keys].drop_duplicates()
    a=att.merge(courses,on=["opening","course"])
    simultaneous=a.loc[a.role.eq("target"),keys].drop_duplicates()
    peers=peers.merge(simultaneous.assign(concurrent=1),on=keys,how="left",validate="one_to_one")
    peers=peers[peers.concurrent.isna()].merge(roster,on=keys,validate="one_to_one")
    a["order"]=a.term_code.map(ORDER)
    group=["student_key","target","role"]
    a["first"]=a.groupby(group).order.transform("min")
    a=a[a.order.eq(a["first"])].copy()
    a=a[~a.duplicated(group,keep=False) & a.solo & a.term_code.str[-1].eq(a.event.str[-1])]
    a=a.merge(roster[["student_key","term_code","position","department_code"]],on=keys,
              suffixes=("_record",""),validate="many_to_one")
    a["rel"]=a.order-a.switch
    a=a[a.rel.isin([-4,-2,0,2])].copy()
    a["post"]=a.rel.ge(0).astype(int)
    a["home"]=a.department_code.eq(a.opening).astype(int)
    a["known_ug"]=a.set_index(keys).index.isin(st.loc[st.degree_type_name.eq("大學")].set_index(keys).index)
    for d in [-2,-1,1,2,3]:
        cols=roster[["student_key","order","active","supply","mandarin"]].copy()
        cols["order"]-=d
        cols=cols.rename(columns={"active":f"bit{d}", "supply":f"supply{d}","mandarin":f"mandarin{d}"})
        a=a.merge(cols,on=["student_key","order"],how="left",validate="many_to_one")
    choices=elect[["student_key","term_code","opening","course_code","course_name","degree"]].drop_duplicates(
        ["student_key","term_code","opening","course_code"]).copy()
    choices["order"]=choices.term_code.map(ORDER)
    # Course history is used only for a retrospective destination audit, never for forecasting.
    hist = meta[meta.term_code.le(audit_end) & meta.professional & meta.attr.eq("選修")]
    hist = hist.groupby(["opening", "course_code"]).agg(
        names=("course_name","nunique"), terms=("term_code","nunique"),
        english_only=("lang",lambda a: a.eq("英語").all()), has_mandarin=("lang",lambda a: a.eq("國語").any()))
    hist["language_history"] = np.select(
        [hist.names.eq(1) & hist.terms.ge(2) & hist.english_only,
         hist.names.eq(1) & hist.has_mandarin],
        ["english_all_terms", "also_mandarin"], default="other")
    choices = choices.merge(hist.language_history, left_on=["opening", "course_code"], right_index=True,
                            how="left", validate="many_to_one")
    if choices.language_history.isna().any():
        raise ValueError("An English elective destination is missing its catalog history")
    case_codes = set(DESTINATIONS.values())
    case_offers = meta[meta.course_code.isin(case_codes) & meta.solo & meta.professional & meta.attr.eq("選修")]
    if (case_offers.groupby("course_code").opening.nunique().ne(1).any()
            or set(case_offers.course_code) != case_codes
            or not case_offers.lang.isin(["國語", "英語", "部份英語"]).all()):
        raise ValueError("Case destination identity or language is ambiguous")
    case_attempts = valid[valid.offering_id.isin(case_offers.offering_id) & valid.target][
        ["student_key", "course_code", "term_code", "teaching_language"]].drop_duplicates().copy()
    case_attempts["order"] = case_attempts.term_code.map(ORDER)
    if audit:
        course_options = att.loc[att.solo & att.professional & att.teaching_language.isin(["英語","國語","部份英語"]),
            ["student_key","term_code","offering_id","opening","course","degree","attr","teaching_language",
             "allocation_label","registration_label","score_ok","credits_num"]].rename(
            columns={"course": "course_code"}).drop_duplicates()
        if include_roster:
            english_major = st.loc[st.department_code.eq("1002") & st.term_code.le(audit_end),"student_key"]
            course_options = course_options[~course_options.student_key.isin(english_major)]
            broad_roster = broad_roster[~broad_roster.student_key.isin(english_major)].copy()
            broad_roster = broad_roster.merge(unknown[keys].drop_duplicates().assign(ambiguous=True),
                                             on=keys,how="left",validate="one_to_one")
            broad_roster = broad_roster[broad_roster.ambiguous.isna()].drop(columns="ambiguous")
            broad_roster = broad_roster.merge(elect[keys].drop_duplicates().assign(active=1),on=keys,
                                             how="left",validate="one_to_one")
            broad_roster["active"] = broad_roster.active.fillna(0).astype(int)
        audit_inputs = (a, choices, course_options, meta)
        return (*audit_inputs, roster, broad_roster) if include_roster else audit_inputs
    return a, courses, roster, peers, choices, case_attempts, case_offers


def construct(events,h=3,role="target"):
    x=events[events.role.eq(role)].dropna(subset=[f"bit{j}" for j in range(1,h+1)]).copy()
    x["seq"]=x[[f"bit{j}" for j in range(1,h+1)]].astype(int).astype(str).agg("".join,axis=1)
    x["any"]=x.seq.str.contains("1").astype(int)
    x["delayed"]=(x.seq.str.startswith("0") & x["any"].eq(1)).astype(int)
    x["freq"]=x.seq.str.count("1")
    x["any_mandarin"]=x[[f"mandarin{j}" for j in range(1,h+1)]].max(axis=1)
    x["any_either"]=x[["any","any_mandarin"]].max(axis=1)
    x["baseline"]=x["bit-1"].fillna(-1).astype(int)
    x["future_supply"]=np.log1p(x[[f"supply{j}" for j in range(1,h+1)]].mean(axis=1))
    return x


def eligible(x, minimum=10, terms=1):
    sizes=x.groupby(["target","post"]).agg(n=("seq","size"),terms=("term_code","nunique"))
    groups=sizes[(sizes.n>=minimum)&(sizes.terms>=terms)].reset_index().groupby("target").size()
    return x[x.target.isin(groups[groups.eq(2)].index)].copy()


def weighted_design(x, variables):
    """Build the nuisance design and row weights for the course-balanced contrast."""
    size=x.groupby(["target","post"]).seq.transform("size").to_numpy()
    weights=1/size
    factors=["target"]+[v for v in variables if v not in ["future_supply","home"]]
    design=pd.get_dummies(x[factors].astype(str),drop_first=True,dtype=float)
    for col in variables:
        if col not in factors:
            design[col]=x[col].astype(float)
    nuis=np.column_stack([np.ones(len(x)),design])
    root=np.sqrt(weights)
    return nuis * root[:, None], root


def fit(x, variables, label, outcome="any"):
    """Course-balanced linear probability contrast, course clusters with small-sample t reference."""
    x=x.reset_index(drop=True)
    if len(x)==0 or x.target.nunique()<2:
        return dict(model=label, estimable=False)
    z, root = weighted_design(x, variables)
    # Residualized treatment protects against unidentified treatment / calendar collinearity.
    post=x.post.to_numpy()*root
    post-=z@np.linalg.lstsq(z,post,rcond=None)[0]
    denom=post@post
    if denom<1e-8:
        return dict(model=label,estimable=False)
    y=x[outcome].to_numpy()*root
    y=y-z@np.linalg.lstsq(z,y,rcond=None)[0]
    estimate=(post@y)/denom
    score=pd.Series(post*(y-estimate*post)).groupby(x.target).sum().to_numpy()
    g=len(score)
    correction=g/(g-1)*(len(y)-1)/(len(y)-np.linalg.matrix_rank(z)-1)
    se=np.sqrt(correction*sum(score**2))/denom
    crit=t_dist.ppf(.975,g-1)
    return dict(model=label,estimable=True,pairs=len(x),students=x.student_key.nunique(),courses=g,
                unit="percentage points" if outcome!="freq" else "participating terms per 100 starts",
                pp=100*estimate,low=100*(estimate-crit*se),high=100*(estimate+crit*se),
                residual_post_information=denom)


def peer_benchmark(x, roster, peers):
    """Contemporaneous descriptive reference, matched on measured background."""
    pp=peers.copy()
    for j in [-1,1,2,3]:
        obs=roster[["student_key","order","active"]].copy()
        obs["order"]-=j
        pp=pp.merge(obs.rename(columns={"active":f"b{j}"}),on=["student_key","order"],
                    how="left",validate="one_to_one")
    pp=pp.dropna(subset=["b1","b2","b3"])
    pp["baseline"]=pp["b-1"].fillna(-1).astype(int)
    pp["peer_any"]=pp[["b1","b2","b3"]].max(axis=1)
    cells=["department_code","term_code","position","baseline"]
    reference=pp.groupby(cells).peer_any.agg(["mean","size"]).reset_index()
    home=x.loc[x.home.eq(1)].copy()
    out=[]
    for detail,min_refs in [("exact",3),("exact",5),("exact",10),("paired_positions",5)]:
        cells_used=cells.copy()
        h=home.copy()
        ref=reference
        if detail=="paired_positions":
            cells_used=["department_code","term_code","position_pair","baseline"]
            h["position_pair"]=(h.position-1)//2
            collapsed=pp.assign(position_pair=(pp.position-1)//2)
            ref=collapsed.groupby(cells_used).peer_any.agg(["mean","size"]).reset_index()
        joined=h.merge(ref[ref["size"].ge(min_refs)],on=cells_used,validate="many_to_one")
        y=eligible(joined)
        if y.empty:
            out.append(dict(detail=detail,min_per_cell=min_refs,home_base=len(home),matched=len(joined),
                            n=0,courses=0))
            continue
        y["gap"]=y["any"]-y["mean"]
        by=y.groupby(["target","post"]).agg(n=("gap","size"),observed=("any","mean"),
                        expected=("mean","mean"),gap=("gap","mean")).reset_index()
        gap=by.pivot(index="target",columns="post",values="gap")
        differences=100*(gap[1]-gap[0])
        m=differences.mean(); g=len(differences)
        margin=t_dist.ppf(.975,g-1)*differences.sem() if g>=2 else np.nan
        out.append(dict(detail=detail,min_per_cell=min_refs,home_base=len(home),matched=len(joined),n=len(y),
                        students=y.student_key.nunique(),courses=g,pre=int(y.post.eq(0).sum()),post=int(y.post.eq(1).sum()),
                        pp=m,low=m-margin,high=m+margin))
        if detail=="exact" and min_refs==5:
            save("peer_courses",by)
    save("peer_benchmark",pd.DataFrame(out))


def compare_destination_languages(x, attempts, offerings):
    """Hold destination course identity fixed and separate enrolment from language of instruction."""
    rows = []
    for anchor, destination in DESTINATIONS.items():
        events = x.loc[x.target.eq(anchor), ["student_key", "order", "post"]].copy()
        catalog = offerings[offerings.course_code.eq(destination)]
        course = attempts[attempts.course_code.eq(destination)]
        windows = pd.concat([events.assign(future=events.order + lag) for lag in (1, 2, 3)])
        windows["available"] = windows.future.isin(catalog.order)
        windows["english_available"] = windows.future.isin(catalog.loc[catalog.lang.eq("英語"), "order"])
        joined = windows.merge(course[["student_key","order","teaching_language"]].rename(columns={"order":"future"}),
                               on=["student_key","future"], how="left")
        joined["took"] = joined.teaching_language.notna()
        joined["took_english"] = joined.teaching_language.eq("英語")
        flags = ["available", "english_available", "took", "took_english"]
        one = joined.groupby(["post","student_key"])[flags].max()
        if ((one.took & ~one.available) | (one.took_english & ~one.english_available)).any() or len(one) != len(events):
            raise ValueError("Student destination is inconsistent with the course calendar")
        for period, group in one.groupby(level="post"):
            rows.append(dict(target=anchor, destination=destination, post=period, starts=len(group),
                             **group.sum().astype(int).to_dict()))
    return pd.DataFrame(rows)


def destinations(x, choices, fixed, case_attempts, case_offers):
    # Each start contributes one total vote, split over tied first-term destinations.
    dest=choices.rename(columns={"order":"dest_order","opening":"dest_dept","course_code":"dest_code"})
    base=x[["target","student_key","order","post","opening"]]
    parts=[]
    for lag in [1,2,3]:
        linked=base.assign(dest_order=base.order+lag).merge(dest.drop(columns="term_code"),
                                                            on=["student_key","dest_order"])
        linked["lag"]=lag
        parts.append(linked)
    links=pd.concat(parts,ignore_index=True)
    keys=["target","student_key"]
    first=links[links.lag.eq(links.groupby(keys).lag.transform("min"))].copy()
    first["vote"]=1/first.groupby(keys).lag.transform("size")
    if not np.isclose(first.vote.sum(),x["any"].sum()):
        raise ValueError("Destination counts do not reproduce selected trajectories")
    history_stats = []
    for history in ("english_all_terms", "also_mandarin", "other"):
        included = links.loc[links.language_history.eq(history), keys].drop_duplicates()
        students = x.merge(included.assign(reached=1), on=keys, how="left", validate="one_to_one")
        students["reached"] = students.reached.fillna(0)
        estimate = fit(students, fixed, history, "reached")
        for period, group in students.groupby("post"):
            history_stats.append(dict(history=history, post=period, starts=len(group), reached=int(group.reached.sum()),
                                      adjusted_pp=estimate["pp"], low=estimate["low"], high=estimate["high"]))
    save("destination_language_histories", pd.DataFrame(history_stats))
    first["outside"]=first.dest_dept.ne(first.opening)*first.vote
    totals=first.groupby(["target","post","dest_dept","dest_code"]).agg(
        name=("course_name","first"),vote=("vote","sum")).reset_index()
    totals["share"]=totals.vote/totals.groupby(["target","post"]).vote.transform("sum")
    ranked=totals.sort_values(["target","post","vote","dest_dept","dest_code"],
                              ascending=[True,True,False,True,True])
    save("leading_destinations",ranked.groupby(["target","post"]).head(3))
    save("outside_anchor_department",first.groupby("post").agg(vote=("vote","sum"),outside=("outside","sum")).reset_index())
    before=ranked[ranked.post.eq(0)].drop_duplicates("target")[["target","dest_dept","dest_code"]]
    retained=links.merge(before.assign(leader=1),on=["target","dest_dept","dest_code"],how="left")
    retained=retained[retained.leader.isna()][keys].drop_duplicates()
    y=x.merge(retained.assign(other_course=1),on=keys,how="left",validate="one_to_one")
    y["other_course"]=y.other_course.fillna(0)
    save("exclude_pre_leader",pd.DataFrame([fit(y,[],"exclude_pre_leader_equal","other_course"),
                                            fit(y,fixed,"exclude_pre_leader_adjusted","other_course")]))
    save("destination_sensitivity_by_course",y.groupby(["target","post"]).agg(n=("seq","size"),
         any_rate=("any","mean"),other_rate=("other_course","mean")).reset_index())
    cases=[]
    for anchor,dest in DESTINATIONS.items():
        flows=links.loc[links.target.eq(anchor)]
        subset=x.loc[x.target.eq(anchor)]
        for period,g in subset.groupby("post"):
            period_links=flows[flows.post.eq(period)]
            chosen=period_links.loc[period_links.dest_code.eq(dest),"student_key"].nunique()
            other=period_links.loc[period_links.dest_code.ne(dest),"student_key"].nunique()
            cases.append(dict(target=anchor,post=period,destination=dest,starts=len(g),
                              any_english=int(g["any"].sum()),took_destination=chosen,
                              any_other_english=other,only_destination=int(g["any"].sum()-other)))
    save("destination_cases",pd.DataFrame(cases))
    paired = compare_destination_languages(x, case_attempts, case_offers)
    verified = paired.merge(pd.DataFrame(cases), on=["target", "destination", "post", "starts"], validate="one_to_one")
    if not verified.took_english.eq(verified.took_destination).all():
        raise ValueError("English-only and language-inclusive destination audits disagree")
    save("destination_same_code_all_languages", paired)
    calendar=frame(DEFAULT_MYSQL,"codex-local","ncu_course_flow_1150012","""
      SELECT o.course_code,o.term_code,o.teaching_language_raw AS language,o.course_attribute_raw AS attribute,
             r.instructor_count,COUNT(*) AS classes
      FROM course_offerings o JOIN course_offering_raw r ON r.offering_row_id=o.offering_id
      WHERE o.offering_status_raw='正常' AND o.course_code IN ('CO3006','CH8071','EC3008')
        AND o.term_code BETWEEN '1051' AND '1142'
      GROUP BY o.course_code,o.term_code,o.teaching_language_raw,o.course_attribute_raw,r.instructor_count
      ORDER BY o.course_code,o.term_code
    """)
    save("destination_offering_history",calendar)


def main():
    a,courses,roster,peers,choices,case_attempts,case_offers=load()
    allx=construct(a)
    x=eligible(allx)
    peer_benchmark(x,roster,peers)
    side=lambda data: data.groupby(["target","post"]).size().unstack(fill_value=0).reindex(columns=[0,1],fill_value=0)
    audit=courses[courses.role.eq("target")][["target","name","opening","event"]].set_index("target")
    audit=audit.join(side(a[a.role.eq("target")]).add_prefix("start_")).join(side(allx).add_prefix("follow_")).fillna(0)
    audit["included"]=audit.index.isin(x.target)
    save("course_window_audit",audit.reset_index())
    agg=x.groupby(["target","name","opening","event","post"]).agg(n=("seq","size"),persons=("student_key","nunique"),
          terms=("term_code","nunique"),any_rate=("any","mean"),immediate=("bit1","mean"),delayed=("delayed","mean"),
          supply=("future_supply","mean"),home=("home","mean"),position=("position","mean")).reset_index()
    save("by_course",agg)
    fixed=["term_code","position","baseline","home"]
    destinations(x,choices,fixed,case_attempts,case_offers)
    models=[fit(x,[],"course_equal"),fit(x,["position","baseline","home"],"background"),
            fit(x,fixed,"calendar_background"),fit(x,fixed+["future_supply"],"calendar_background_supply")]
    for val in ["bit1","delayed","freq","any_mandarin","any_either"]:
        models.append(fit(x,fixed,"calendar_"+val,val))
    for h in [1,2]:
        c=eligible(construct(a,h))
        models.append(fit(c,fixed,f"follow_{h}"))
    shared=x.groupby(["target","teacher"]).post.transform("nunique").eq(2) & x.teacher.ne("")
    for name,sub in [("same_teacher",x[shared]),("two_terms_each",eligible(x,terms=2)),
                     ("anchored_ug_label",x[x.known_ug]),("home_students",x[x.home.eq(1)]),
                     ("no_previous_elective",x[x.baseline.eq(0)])]:
        models.append(fit(eligible(sub),fixed,name))
    unique=x.sort_values(["student_key","order","target"]).drop_duplicates("student_key")
    models.append(fit(eligible(unique),fixed,"earliest_one_per_student"))
    departments=[]
    for dep in sorted(x.opening.unique()):
        departments.append(fit(x[x.opening.ne(dep)],fixed,str(dep)))
    save("leave_department_out",pd.DataFrame(departments))
    loo=[fit(x[x.target.ne(code)],fixed,code) for code in sorted(x.target.unique())]
    save("leave_course_out",pd.DataFrame(loo))
    main_pp=models[2]["pp"]
    jack=[]
    for label,drop in [("course",loo),("department",departments)]:
        b=np.array([row["pp"] for row in drop])
        se=np.sqrt((len(b)-1)/len(b)*sum((b-b.mean())**2))
        margin=t_dist.ppf(.975,len(b)-1)*se
        jack.append(dict(unit=label,groups=len(b),pp=main_pp,low=main_pp-margin,high=main_pp+margin,
                         omit_min=b.min(),omit_max=b.max()))
    save("jackknife",pd.DataFrame(jack))
    overlap=x.groupby("term_code").post.nunique()
    restrict=eligible(x[x.term_code.isin(overlap[overlap.eq(2)].index)])
    models.append(fit(restrict,fixed,"calendar_overlap"))
    previous=eligible(x.dropna(subset=["bit-1"]))
    models.append(fit(previous,["term_code","position","home"],"prior_term_check","bit-1"))
    save("model_contrasts",pd.DataFrame(models))
    route=x.groupby(["post","seq"]).size().rename("n").reset_index()
    save("sequence_counts",route)
    # Hamming/PAM on all eight actual three-term patterns, with zeros retained and a common codebook.
    counts=x.seq.value_counts().sort_index()
    s=list(counts.index); w=counts.to_numpy(); d=hamming(s)
    fits=[]; assignments={}
    for k in range(2,min(5,len(s)-1)+1):
        med,lab,cost=weighted_pam(d,w,k)
        fits.append(dict(k=k,silhouette=weighted_silhouette(d,w,lab),smallest=np.bincount(lab,weights=w).min()/w.sum()))
        assignments[k]=[s[med[j]] for j in lab]
    quality=pd.DataFrame(fits)
    k=int(quality[quality.smallest.ge(.05)].sort_values(["silhouette","k"],ascending=[False,True]).iloc[0].k)
    x["medoid"]=x.seq.map(dict(zip(s,assignments[k])))
    save("cluster_selection",quality)
    save("common_cluster_profiles",x.groupby(["medoid","post","seq"]).size().rename("n").reset_index())
    # More than one equally close medoid is possible on three binary positions.
    medmat=d[:,[s.index(rep) for rep in sorted(x.medoid.unique())]]
    ties=(medmat==medmat.min(axis=1,keepdims=True)).sum(axis=1)>1
    tie_share=np.average(ties,weights=w)
    estimates=[]
    for rep in sorted(x.medoid.unique()):
        x["member"]=x.medoid.eq(rep).astype(int)
        estimates.append(fit(x,fixed,rep,"member"))
    save("cluster_contrasts",pd.DataFrame(estimates))
    # Enforce one disjoint cohort per course for the clustered contrast and the marker.
    assert not x.duplicated(["student_key","target"]).any()
    motifs=[]
    for post,g in x.groupby("post"):
        c=g.seq.value_counts()
        patterns=prefixspan(c.index,c.values,min_support=max(1,int(np.ceil(len(g)*.05))),max_length=3)
        for pat,n in patterns.items():
            if len(pat)>1:
                motifs.append(dict(post=post,pattern="".join(pat),n=len(g),**support_counts(c.index,pat,c.values)))
    save("motifs",pd.DataFrame(motifs))
    # Fixed one-of-first-two participation: sequence order vs count, evaluated on later index terms.
    x["past2"]=x.seq.str[:2]; x["n2"]=x.past2.str.count("1")
    save("order_at_fixed_count",x.groupby(["post","past2"]).bit3.agg(["size","sum","mean"]).reset_index())
    forecasts=[]
    for term,g in x.groupby("order"):
        train=x[x.order.add(3).lt(term)]
        train=train[~train.student_key.isin(g.student_key)]
        if train.student_key.nunique()<100 or len(g)<10: continue
        scores={}
        scores["training_mean"]=float(np.sum((g.bit3-train.bit3.mean())**2))
        train=train.copy(); g=g.copy()
        early=train.past2.value_counts().sort_index()
        early_seq=list(early.index)
        if len(early_seq)>2:
            dist=hamming(early_seq)
            choices=[]
            for ncl in range(2,min(3,len(early_seq)-1)+1):
                med,labels,_=weighted_pam(dist,early.values,ncl)
                if np.bincount(labels,weights=early.values).min()>=.05*early.sum():
                    choices.append((weighted_silhouette(dist,early.values,labels),[early_seq[j] for j in med]))
            if choices:
                representatives=max(choices,key=lambda item:item[0])[1]
            else:
                representatives=[early.idxmax()]
        else:
            representatives=early_seq
        possible=["00","01","10","11"]
        encode={s:min(representatives,key=lambda r:sum(a!=b for a,b in zip(s,r))) for s in possible}
        train["early_pam"]=train.past2.map(encode); g["early_pam"]=g.past2.map(encode)
        for feature in ["n2","past2","early_pam"]:
            stats=train.groupby([feature,"post"]).bit3.agg(["sum","count"])
            prior=train.bit3.mean()
            rates=(stats["sum"]+10*prior)/(stats["count"]+10)
            pred=g.set_index([feature,"post"]).index.map(rates).to_numpy(dtype=float)
            # If an exposure period is absent, fall back to the training feature, then global prevalence.
            pooled=train.groupby(feature).bit3.agg(["sum","count"])
            fallback=g[feature].map((pooled["sum"]+10*prior)/(pooled["count"]+10)).fillna(prior)
            pred=np.where(np.isnan(pred),fallback,pred)
            scores[feature]=float(np.sum((pred-g.bit3)**2))
        forecasts.append(dict(term=TERMS[term],test=len(g),train=len(train),
                              pam_groups=len(representatives),**scores))
    save("ordered_vs_count_forecast",pd.DataFrame(forecasts))
    # Audit comparator contamination before interpreting a target/control contrast.
    comps=construct(a,role="comparison")
    comparisons=[]
    for target in CHECKS:
        tar=allx[allx.target.eq(target)]
        con=comps[comps.target.eq(target)]
        for period in [0,1]:
            t=tar[tar.post.eq(period)]; c=con[con.post.eq(period)]
            both=set(zip(t.student_key,t.order)) & set(zip(c.student_key,c.order))
            treated_keys=set(zip(allx.student_key,allx.order))
            other=sum((i,j) in treated_keys for i,j in zip(c.student_key,c.order))
            comparisons.append(dict(target=target,control=CHECKS[target],post=period,
                target_n=len(t),control_n=len(c),same_person_term=len(both),
                control_coincides_with_any_candidate=other,
                target_rate=t["any"].mean(),control_rate=c["any"].mean()))
    save("comparison_overlap",pd.DataFrame(comparisons))
    summary=dict(parent=roster.student_key.nunique(),candidate_courses=int(audit.shape[0]),included=int(x.target.nunique()),
                 students=int(x.student_key.nunique()),events=len(x),departments=x.opening.nunique(),k=k,
                 initial_starts=int((a.role=="target").sum()),window_before_minimum=len(allx),
                 common_students_across_periods=len(set(x.loc[x.post.eq(0),"student_key"])&set(x.loc[x.post.eq(1),"student_key"])),
                 prior_missing=int(x.baseline.eq(-1).sum()),tied_medoid_pct=100*tie_share,
                 overlapping_starts=int(x.duplicated(["student_key","order"],keep=False).sum()))
    save("alternative_outcomes",x.groupby("post").agg(n=("seq","size"),any_eng=("any","mean"),
        any_mandarin=("any_mandarin","mean"),any_either=("any_either","mean")).reset_index())
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(summary,flush=True)
    print(pd.DataFrame(models).round(3).to_string(index=False),flush=True)


if __name__=="__main__":
    main()
