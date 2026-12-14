"""Check how withdrawal, school-year shocks, and actual class openings affect path interpretation."""

from analyze_switch_paths import construct, eligible, fit, load
from audit_switch_pathways import FIXED, KEYS, flag_enrolment, link_windows, save


def participation_endpoints(events, registration):
    selected = registration[registration.attr.eq("選修") & registration.teaching_language.eq("英語")]
    destination = link_windows(events, selected, (1, 2, 3))
    destination["withdrawal"] = (destination.registration_label.eq("停修") |
                                 destination.allocation_label.eq("停修"))
    destination["unattended"] = destination.registration_label.eq("未到")
    numeric = destination.score_ok & ~destination.withdrawal & ~destination.unattended
    finished = numeric | (
        destination.registration_label.isin(["一般課程通過","一般課程不通過","境外課程通過","境外課程不通過"])
        & ~destination.withdrawal & ~destination.unattended)
    events = events.copy()
    events["nonwithdrawn"] = flag_enrolment(events, destination[~destination.withdrawal & ~destination.unattended],
                                           "nonwithdrawn")
    events["documented_grade"] = flag_enrolment(events,destination[finished],"documented_grade")
    events["withdrawal"] = flag_enrolment(events,destination[destination.withdrawal],"withdrawal")
    events["unattended"] = flag_enrolment(events,destination[destination.unattended],"unattended")
    events["no_grade_among_selected"] = events["any"] - events.documented_grade
    events["lost_under_nonwithdrawn"] = events["any"] - events.nonwithdrawn
    assert flag_enrolment(events,destination,"original").eq(events["any"]).all()
    assert events.documented_grade.le(events.nonwithdrawn).all()
    outcomes = ["any","nonwithdrawn","documented_grade","withdrawal","unattended",
                "no_grade_among_selected","lost_under_nonwithdrawn"]
    save("registration_endpoints",events.groupby("post")[outcomes].agg(["sum","mean"]).reset_index())
    save("registration_endpoints_by_course",events.groupby(["target","post"])[outcomes].sum().reset_index())
    save("registration_endpoint_models",[fit(events,FIXED,label,label) for label in outcomes])

    earliest = destination.groupby(KEYS).lag.transform("min")
    first = destination[destination.lag.eq(earliest)]
    first_numeric = flag_enrolment(events,first.loc[finished.reindex(first.index)],"first_documented")
    events["first_documented"] = first_numeric
    events["grade_later"] = events.documented_grade-events.first_documented
    save("registration_completion_timing",events.groupby("post").agg(
        n=("target","size"), enrolled=("any","sum"), documented=("documented_grade","sum"),
        documented_in_first_term=("first_documented","sum"), documented_later=("grade_later","sum")).reset_index())
    rows = []
    for subset,label in [(events[events.term_code.lt("1111")],"through_1102"),
                         (events[events.term_code.ge("1101")],"from_1101"),
                         (events[~events.term_code.isin(["1101","1102"])],"omit_110_schoolyear")]:
        kept = eligible(subset)
        for outcome in ("any","documented_grade"):
            rows.append(fit(kept,FIXED,f"{label}_{outcome}",outcome))
    save("registration_calendar_checks",rows)


def course_opportunities(events, registration, catalog):
    # Include all eligible instruction languages when holding the destination code fixed.
    flow_cases = {"CO3004":"CO3006","CH2006":"CH8071","EC2003":"EC3008"}
    rows = []
    for source,destination in flow_cases.items():
        starts = events[events.target.eq(source)].copy()
        offering = catalog[catalog.course_code.eq(destination) & catalog.solo & catalog.professional &
                           catalog.attr.eq("選修") & catalog.lang.isin(["英語","國語","部份英語"])]
        assert offering.opening.nunique()==1
        registration_for_course = registration[registration.offering_id.isin(offering.offering_id)]
        hits = link_windows(starts,registration_for_course,(1,2,3))
        for lag in (1,2,3):
            order = starts.order+lag
            starts[f"visible_{lag}"] = order.isin(offering.order)
            starts[f"english_option_{lag}"] = order.isin(offering.loc[offering.lang.eq("英語"),"order"])
            by_lag = hits[hits.lag.eq(lag)]
            starts[f"selected_{lag}"] = flag_enrolment(starts,by_lag,"selected")
            starts[f"english_selected_{lag}"] = flag_enrolment(starts,by_lag[by_lag.teaching_language.eq("英語")],"english")
        for period,group in starts.groupby("post"):
            for lag in (1,2,3):
                subset = group[group[f"visible_{lag}"]]
                if subset.empty:
                    continue
                rows.append(dict(target=source,destination=destination,post=period,lag=lag,starts=len(group),
                                 with_class=len(subset),with_english_class=int(subset[f"english_option_{lag}"].sum()),
                                 selected=int(subset[f"selected_{lag}"].sum()),
                                 english_selected=int(subset[f"english_selected_{lag}"].sum())))
    save("destination_opportunity_by_lag",rows)


def main():
    source, _, registration, catalog, _, _ = load(audit=True,include_roster=True)
    events = eligible(construct(source)).reset_index(drop=True)
    print(f"Verified {len(events)} original research starts.",flush=True)
    participation_endpoints(events,registration)
    course_opportunities(events,registration,catalog)
    print("Completed participation endpoints and matched destination calendars.",flush=True)


if __name__ == "__main__":
    main()
