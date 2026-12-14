"""Trace a crude second-to-third-term shift to start courses and actual destinations."""
import numpy as np
import pandas as pd

from analyze_switch_paths import TERMS, construct, eligible, load, weighted_design
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, KEYS, link_windows, save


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
    anchors = {"OS2008": ("2006", "OS7086", 2), "CH2006": ("3004", "CH8071", 3)}
    rows = []
    for target, (opening, course, lag) in anchors.items():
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
    print(f"Reconciled second- and third-term routes for {len(events)} starts.", flush=True)


if __name__ == "__main__":
    main()
