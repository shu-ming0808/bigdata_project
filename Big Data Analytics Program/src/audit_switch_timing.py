"""Trace a crude second-to-third-term shift to start courses and actual destinations."""
import numpy as np
import pandas as pd

from analyze_switch_paths import ORDER, TERMS, construct, eligible, fit, load, weighted_design
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, KEYS, link_windows, save


TIMING_CASES = {"OS2008": ("2006", "OS7086", 2), "CH2006": ("3004", "CH8071", 3)}


def timing_decomposition(events):
    events = events.assign(timing=events.seq.eq("001").astype(int) - events.seq.eq("010").astype(int))
    counts = events.groupby(["target", "post"]).timing.agg(starts="size", rate="mean")
    counts["share"] = counts.starts / counts.groupby("post").starts.transform("sum")
    sides = counts.unstack("post")
    sides["within_pp"] = 100 * sides.share.mean(axis=1) * (sides.rate[1] - sides.rate[0])
    sides["mix_pp"] = 100 * sides.rate.mean(axis=1) * (sides.share[1] - sides.share[0])
    sides["contribution_pp"] = sides.within_pp + sides.mix_pp
    observed = events.groupby("post").timing.mean().diff().iloc[-1] * 100
    if not np.isclose(sides.contribution_pp.sum(), observed):
        raise ValueError("Timing decomposition must equal the pooled difference")
    result = sides[["within_pp", "mix_pp", "contribution_pp"]].droplevel(1, axis=1).reset_index()
    return result


def timing_destination_votes(events, english):
    z, root = weighted_design(events, FIXED)
    treatment = events.post.to_numpy() * root
    v = treatment - z @ np.linalg.lstsq(z, treatment, rcond=None)[0]
    if v @ v < 1e-8:
        raise ValueError("No residual variation in language for timing comparison")
    side_n = events.groupby("post").seq.transform("size")
    events = events.assign(
        adjusted_weight=v * root / (v @ v),
        crude_weight=(2 * events.post - 1) / side_n,
        timing=events.seq.eq("001").astype(int) - events.seq.eq("010").astype(int),
    )
    links = link_windows(events[events.timing.ne(0)], english.rename(columns={"opening": "destination_opening"}),
                         (2, 3))
    links = links.merge(events[KEYS + ["seq", "adjusted_weight", "crude_weight", "timing"]],
                        on=KEYS, validate="many_to_one")
    valid_lag = (links.seq.eq("001") & links.lag.eq(3)) | (links.seq.eq("010") & links.lag.eq(2))
    if not valid_lag.all() or len(links[KEYS].drop_duplicates()) != events.timing.ne(0).sum():
        raise ValueError("Destination semester disagrees with the student sequence")
    links = links.drop_duplicates(KEYS + ["destination_opening", "course_code"])
    n = links.groupby(KEYS).course_code.transform("size")
    links["votes"] = 1 / n
    for scale in ("crude", "adjusted"):
        links[f"{scale}_pp"] = 100 * links.votes * links.timing * links[f"{scale}_weight"]
        expected = 100 * (events.timing * events[f"{scale}_weight"]).sum()
        if not np.isclose(links[f"{scale}_pp"].sum(), expected):
            raise ValueError(f"Destination votes do not reconstruct {scale} timing contrast")
    keys = ["target", "destination_opening", "course_code", "lag", "post"]
    return links.groupby(keys, as_index=False)[["votes", "crude_pp", "adjusted_pp"]].sum()


def timing_case_calendar(events, catalog, enrolments):
    rows = []
    for target, (opening, course, lag) in TIMING_CASES.items():
        subset = events[events.target.eq(target)].copy()
        catalog_case = catalog[catalog.opening.eq(opening) & catalog.course_code.eq(course)
                               & catalog.solo & catalog.professional & catalog.attr.eq("選修")]
        availability = catalog_case.groupby("order").lang.agg(
            english=lambda lang: lang.eq("英語").sum(), other=lambda lang: lang.ne("英語").sum())
        registered = enrolments[enrolments.opening.eq(opening) & enrolments.course_code.eq(course)
                               & enrolments.attr.eq("選修") & enrolments.teaching_language.eq("英語")]
        links = link_windows(subset, registered.rename(columns={"opening": "destination_opening"}), (lag,))
        selected = links.set_index(KEYS).index
        subset["any_english_section"] = subset.set_index(KEYS).index.isin(selected)
        subset["only_at_lag"] = subset.any_english_section & subset.seq.eq("010" if lag == 2 else "001")
        summary = subset.groupby(["post", "order", "term_code"], as_index=False).agg(
            starts=("seq", "size"), selected=("any_english_section", "sum"), only_at_lag=("only_at_lag", "sum"))
        summary["destination_order"] = summary.order + lag
        summary["destination_term"] = summary.destination_order.map(dict(enumerate(TERMS)))
        summary = summary.join(availability, on="destination_order").fillna({"english": 0, "other": 0})
        rows.append(summary.assign(target=target, course_code=course, lag=lag)
                    .drop(columns=["order", "destination_order"]))
    return pd.concat(rows, ignore_index=True)


def language_invariant_case_paths(events, catalog, enrolments, sample):
    """Recode one actual course at a time while holding all starts and terms fixed."""
    elective = enrolments[enrolments.attr.eq("選修")].rename(columns={"opening": "destination_opening"})
    summaries, slots = [], []
    for target, (opening, course, focus) in TIMING_CASES.items():
        starts = events[events.target.eq(target)].copy().set_index(KEYS)
        links = link_windows(starts.reset_index(), elective, (1, 2, 3))
        is_case = links.destination_opening.eq(opening) & links.course_code.eq(course)
        is_english = links.teaching_language.eq("英語")
        course_links = links[is_case]
        options = catalog[catalog.opening.eq(opening) & catalog.course_code.eq(course)
                          & catalog.solo & catalog.professional & catalog.attr.eq("選修")]
        availability = options.groupby("order").lang.agg(
            english_classes=lambda lang: lang.eq("英語").sum(),
            other_classes=lambda lang: lang.ne("英語").sum())
        bits = {}
        for label, selected in {
            "observed": links[is_english],
            "include_case_any_language": links[is_english | is_case],
            "exclude_case": links[is_english & ~is_case],
        }.items():
            took = selected.set_index(KEYS + ["lag"]).index
            bits[label] = np.column_stack([
                pd.MultiIndex.from_arrays([starts.index.get_level_values(col) for col in KEYS] +
                                          [np.full(len(starts), period)]).isin(took)
                for period in (1, 2, 3)
            ])
        expected = starts[["bit1", "bit2", "bit3"]].to_numpy(dtype=bool)
        if not np.array_equal(bits["observed"], expected):
            raise ValueError(f"Rebuilt pathways must match observed pathways for {target}")
        for label, matrix in bits.items():
            patterns = ["".join(map(str, row)) for row in matrix.astype(int)]
            tab = starts.assign(path=patterns).groupby(["post", "path"]).size()
            summaries.append(tab.rename("starts").reset_index().assign(
                sample=sample, target=target, course_code=course, definition=label))
        for period in (1, 2, 3):
            selection = course_links[course_links.lag.eq(period)]
            flags = {label: starts.index.isin(rows.set_index(KEYS).index)
                     for label, rows in {
                         "took_course": selection,
                         "took_english": selection[selection.teaching_language.eq("英語")],
                         "took_other": selection[selection.teaching_language.ne("英語")],
                     }.items()}
            counts = starts.assign(**flags).groupby(["post", "term_code", "order"], as_index=False).agg(
                starts=("seq", "size"), **{label: (label, "sum") for label in flags})
            counts["destination_order"] = counts.order + period
            counts["destination_term"] = counts.destination_order.map(dict(enumerate(TERMS)))
            counts = counts.join(availability, on="destination_order").fillna(
                {"english_classes": 0, "other_classes": 0})
            if not ((counts.took_english.eq(0) | counts.english_classes.gt(0)) &
                    (counts.took_other.eq(0) | counts.other_classes.gt(0))).all():
                raise ValueError(f"Observed selections must have a matching offered language for {course}")
            slots.append(counts.assign(sample=sample, target=target, course_code=course,
                                       lag=period, focal_lag=focus).drop(columns=["order", "destination_order"]))
    return pd.concat(summaries, ignore_index=True), pd.concat(slots, ignore_index=True)


def contemporaneous_case_reference(events, roster, enrolments):
    """Describe destination enrolment among comparable visible students without the anchor."""
    cohort = roster.assign(position=roster.order - roster.groupby("student_key").order.transform("min") + 1)
    visible = cohort.set_index(["student_key", "order"]).index
    for lag in (1, 2, 3):
        cohort = cohort[pd.MultiIndex.from_arrays([cohort.student_key, cohort.order + lag]).isin(visible)]
    keys = ["term_code", "department_code", "position"]
    rows = []
    for target, (opening, course, lag) in TIMING_CASES.items():
        study = events[events.target.eq(target)].copy()
        # Exclude students with a selection of the anchor in the audited records.
        # Do not infer whether other students were required to take the anchor.
        (anchor_opening,) = study.opening.unique()
        anchor_attempts = enrolments[enrolments.opening.eq(anchor_opening) & enrolments.course_code.eq(target)]
        selected_anchor = anchor_attempts.set_index(["student_key", "term_code"]).index
        peers = cohort[~cohort.set_index(["student_key", "term_code"]).index.isin(selected_anchor)]
        peers = peers.merge(study[keys].drop_duplicates(), on=keys, validate="many_to_one")
        destination = enrolments[enrolments.opening.eq(opening) & enrolments.course_code.eq(course)
                                  & enrolments.attr.eq("選修")].copy()
        destination["order"] = destination.term_code.map(ORDER)
        selected_destination = destination.set_index(["student_key", "order"]).index
        for frame in (study, peers):
            expected = pd.MultiIndex.from_arrays([frame.student_key, frame.order + lag])
            frame["selected"] = expected.isin(selected_destination)
        cells = study.groupby(keys).selected.agg(starts="size", selected="sum")
        peer_cells = peers.groupby(keys).selected.agg(peer_n="size", peer_selected="sum")
        cells = cells.join(peer_cells).fillna({"peer_n": 0, "peer_selected": 0}).reset_index()
        cells["supported"] = cells.peer_n.ge(5)
        for term, subset in cells.groupby("term_code"):
            match = subset[subset.supported]
            expected_selected = (match.starts * match.peer_selected / match.peer_n).sum()
            rows.append(dict(target=target, course_code=course, term_code=term, lag=lag,
                             starts=subset.starts.sum(), selected=subset.selected.sum(),
                             matched_starts=match.starts.sum(), matched_selected=match.selected.sum(),
                             peer_n=match.peer_n.sum(), peer_selected=match.peer_selected.sum(),
                             standardized_peer_rate=(expected_selected / match.starts.sum()
                                                     if match.starts.sum() else np.nan)))
    return pd.DataFrame(rows)


def case_coenrolment(events, enrolments):
    """Find how destination participants are distributed across anchor sections and required courses."""
    sections, backgrounds, schedules = [], [], []
    for target, (opening, course, lag) in TIMING_CASES.items():
        starts = events[events.target.eq(target)].copy()
        destination = enrolments[enrolments.opening.eq(opening) & enrolments.course_code.eq(course)
                                  & enrolments.attr.eq("選修")]
        links = link_windows(starts, destination.rename(columns={"opening": "destination_opening"}), (lag,))
        starts["selected"] = starts.set_index(KEYS).index.isin(links.set_index(KEYS).index)
        section_counts = starts.groupby(["term_code", "offering_id"]).selected.agg(starts="size", selected="sum")
        sections.append(section_counts.reset_index().assign(target=target, course_code=course))
        cells = starts.groupby(["term_code", "home", "position"]).selected.agg(starts="size", selected="sum")
        backgrounds.append(cells.reset_index().assign(target=target, course_code=course))

        required = enrolments[enrolments.attr.eq("必修") & enrolments.course_code.ne(target)]
        required = required.rename(columns={"opening": "destination_opening"})
        linked = link_windows(starts, required, (0, lag))
        linked = linked[linked.department_code.eq(linked.destination_opening)]
        linked = linked.merge(starts[KEYS + ["term_code", "selected"]].rename(columns={"term_code": "anchor_term"}),
                              on=KEYS, validate="many_to_one")
        linked = linked.drop_duplicates(KEYS + ["lag", "course_code"])
        counts = linked.groupby(["anchor_term", "lag", "course_code"]).selected.agg(
            took_required="size", both="sum")
        denom = starts.groupby("term_code").selected.agg(starts="size", selected="sum")
        schedules.append(counts.join(denom, on="anchor_term").reset_index().assign(target=target))
    return [pd.concat(group, ignore_index=True) for group in (sections, backgrounds, schedules)]


def timing_by_destination_degree(events, english, sample):
    links = link_windows(events, english.rename(columns={"opening": "destination_opening"}), (1, 2, 3))
    starts = events.set_index(KEYS)
    known_non_bachelor = {"碩士班", "博士班", "碩博同修"}
    selections = {
        "all": links,
        "bachelor": links[links.degree.eq("學士班")],
        "bachelor_or_other": links[~links.degree.isin(known_non_bachelor)],
        "graduate": links[links.degree.isin(known_non_bachelor)],
    }
    counts, estimates = [], []
    for scope, selected in selections.items():
        columns = [starts.index.isin(selected[selected.lag.eq(lag)].set_index(KEYS).index)
                   for lag in (1, 2, 3)]
        sequences = ["".join(map(str, row)) for row in np.column_stack(columns).astype(int)]
        if scope == "all" and sequences != starts.seq.tolist():
            raise ValueError("Degree-specific links must reproduce each original sequence")
        scoped = events.assign(degree_sequence=sequences)
        scoped["only_second"] = scoped.degree_sequence.eq("010").astype(int)
        scoped["only_third"] = scoped.degree_sequence.eq("001").astype(int)
        scoped["timing"] = scoped.only_third - scoped.only_second
        counts.append(scoped.groupby("post", as_index=False).agg(
            starts=("seq", "size"), only_second=("only_second", "sum"), only_third=("only_third", "sum"))
            .assign(sample=sample, scope=scope))
        estimates.append(dict(sample=sample, **fit(scoped, FIXED, scope, "timing")))
    return pd.concat(counts, ignore_index=True), pd.DataFrame(estimates)


def main():
    source, english, enrolments, catalog, _, roster = load(audit=True, include_roster=True)
    events = eligible(construct(source)).reset_index(drop=True)
    components = timing_decomposition(events)
    destinations = timing_destination_votes(events, english)
    save("timing_decomposition", components)
    save("timing_destination_votes", destinations)
    save("timing_case_calendar", timing_case_calendar(events, catalog, enrolments))
    anchors = broad_followup_anchors(catalog, enrolments, roster)
    visible = observed_followup(anchors, 3)
    same_courses = eligible(visible[visible.target.isin(events.target)])
    save("timing_case_calendar_visible", timing_case_calendar(same_courses, catalog, enrolments))
    save("timing_decomposition_visible", timing_decomposition(same_courses))
    primary = language_invariant_case_paths(events, catalog, enrolments, "primary")
    visible = language_invariant_case_paths(same_courses, catalog, enrolments, "visible")
    save("timing_case_path_recoding", pd.concat([primary[0], visible[0]], ignore_index=True))
    save("timing_case_all_language_slots", pd.concat([primary[1], visible[1]], ignore_index=True))
    save("timing_case_contemporaneous_reference", contemporaneous_case_reference(same_courses, roster, enrolments))
    for label, data in zip(("sections", "background", "required_overlap"),
                           case_coenrolment(same_courses, enrolments), strict=True):
        save(f"timing_case_{label}", data)
    scopes = [timing_by_destination_degree(data, english, label) for label, data in
              [("primary", events), ("visible", same_courses)]]
    save("timing_destination_degree_counts", pd.concat([pair[0] for pair in scopes], ignore_index=True))
    save("timing_destination_degree_models", pd.concat([pair[1] for pair in scopes], ignore_index=True))
    print(f"Reconciled second- and third-term routes for {len(events)} starts.", flush=True)


if __name__ == "__main__":
    main()
