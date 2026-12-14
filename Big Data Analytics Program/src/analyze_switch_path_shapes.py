"""Compare distinct post-anchor sequence shapes on one common denominator."""

import numpy as np
import pandas as pd

from analyze_switch_paths import OUT, construct, eligible, fit, load
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, save

PATHS = {
    "none":"000",
    "one_immediate":"100",
    "one_delayed":"001 010",
    "consecutive":"011 110 111",
    "return_after_gap":"101",
}


def classify_paths(sequences):
    names = {sequence:name for name,patterns in PATHS.items() for sequence in patterns.split()}
    labels = sequences.map(names)
    if labels.isna().any():
        raise ValueError("Expected three fully observed binary semesters for every path")
    return labels


def shape_contrasts(events, label):
    events = events.assign(path=classify_paths(events.seq))
    flags = list(PATHS)
    events = events.join(pd.DataFrame({name:events.path.eq(name).astype(int) for name in flags}))
    if not events[flags].sum(axis=1).eq(1).all():
        raise ValueError("Every student-course start must have exactly one path")
    counts = events.groupby("post")[flags+["any"]].sum()
    counts.insert(0,"starts",events.groupby("post").size())
    save(f"pathshape_counts_{label}",counts.reset_index())
    save(f"pathshape_course_{label}",events.groupby(["target","post","path"]).size().rename("n").reset_index())

    rows = []
    for name, adjust in [("equal_course",[]),("calendar",FIXED)]:
        for flag in flags+["any"]:
            rows.append(dict(scope=name,**fit(events,adjust,flag,flag)))
    comparable = pd.DataFrame(rows)
    if not np.allclose(comparable[comparable.model.ne("any")].groupby("scope").pp.sum().to_numpy(),0.0):
        raise ValueError("Contrast estimates for mutually exclusive pathways must sum to zero")
    save(f"pathshape_models_{label}",comparable)


def persistence_at_previous_state(events):
    transitions = []
    for first,second in [(1,2),(2,3)]:
        for previous_state,group in events.groupby(f"bit{first}"):
            for post,side in group.groupby("post"):
                continuing = int(side[f"bit{second}"].sum())
                transitions.append(dict(first=first,second=second,previous=int(previous_state),post=post,
                                        n=len(side),continues=continuing))
    save("pathshape_adjacent_risk",transitions)

    # For third-period participation following a zero, compare the two histories rather than
    # asserting that the most recent semester alone determines a Markov transition.
    history = events.assign(first_two=events.seq.str[:2]).groupby(["post","first_two"]).agg(
        n=("seq","size"),third=("bit3","sum")).reset_index()
    save("pathshape_two_period_history",history)
    estimates = []
    for trace in ("00","01","10","11"):
        possible = eligible(events[events.seq.str.startswith(trace)],minimum=10)
        if possible.target.nunique()<4:
            estimates.append(dict(subgroup=trace,estimable=False,pairs=len(possible),
                                  courses=possible.target.nunique(),reason="fewer_than_four_courses"))
            continue
        result = fit(possible, FIXED, trace, "bit3")
        estimates.append(dict(subgroup=trace,**result))
    save("pathshape_history_models",estimates)


def repeating_by_course(events):
    """Compare where repeat participants appear, holding the parent sample fixed."""
    events = events.assign(
        repeated=events.freq.ge(2),
        contiguous=events.seq.isin(["011","110","111"]),
        return_after_gap=events.seq.eq("101"),
        early=events.seq.isin(["100","101","110","111"]),
    )
    marked = events.groupby(["target","post"]).agg(
        total=("seq","size"),ever=("any","sum"),repeat=("repeated","sum"),
        next=("early","sum"),consecutive=("contiguous","sum"),returning=("return_after_gap","sum")).reset_index()
    save("pathshape_repeat_course",marked)
    verified = pd.read_csv(OUT/"sequence_counts.csv",dtype={"seq":str})
    actual = events.groupby(["post","seq"]).size().rename("n").reset_index()
    if not actual.equals(verified):
        raise ValueError("Expected the published primary path sample")


def main():
    source, _, enrolments, catalog, _, roster = load(audit=True,include_roster=True)
    sample = eligible(construct(source)).reset_index(drop=True)
    print(f"Verified {len(sample)} comparable starts.",flush=True)
    shape_contrasts(sample,"complete")
    persistence_at_previous_state(sample)
    repeating_by_course(sample)
    broad = observed_followup(broad_followup_anchors(catalog,enrolments,roster),3)
    shape_contrasts(eligible(broad[broad.target.isin(sample.target.unique())]),"fixed_courses")
    shape_contrasts(eligible(broad),"broader")
    print("Saved path shape and time-specific transition summaries.",flush=True)


if __name__ == "__main__":
    main()
