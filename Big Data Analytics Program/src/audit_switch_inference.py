"""Check dependence and few-cluster uncertainty in the three-term pathway contrast."""
from itertools import product

import numpy as np
import pandas as pd
from scipy.stats import t

from analyze_switch_paths import construct, eligible, fit, load, weighted_design
from analyze_switch_transitions import broad_followup_anchors, observed_followup
from audit_switch_pathways import FIXED, save


def cr1(groups, n, rank):
    return groups / (groups - 1) * (n - 1) / (n - rank)


def cluster_variance(scores, groups, rank):
    totals = scores.groupby(groups, sort=False).sum()
    return cr1(len(totals), len(scores), rank) * np.square(totals).sum()


def wild_bases(z, v, residual, membership, signs):
    """Each column is a restricted-residual perturbation for one group."""
    changes = residual[:, None] * membership
    changes -= z @ np.linalg.lstsq(z, changes, rcond=None)[0]
    delta = v @ changes / (v @ v)
    unrestricted = changes - v[:, None] * delta
    group_scores = membership.T @ (v[:, None] * unrestricted)
    return signs @ delta, signs @ group_scores.T


def sign_design(groups):
    membership = pd.get_dummies(groups, dtype=float).to_numpy()
    signs = np.array(list(product([-1.0, 1.0], repeat=membership.shape[1])))
    return membership, signs


def sign_probability(delta, star_se, observed_t):
    # Include ties, including the original outcomes recreated by all-positive signs.
    return np.mean(np.abs(delta) >= (observed_t - 1e-10) * star_se - 1e-13)


def restricted_sign_test(z, v, y, groups, rank, beta, se):
    membership, signs = sign_design(groups)
    count = membership.shape[1]
    base_delta, base_scores = wild_bases(z, v, y, membership, signs)
    null_delta, null_scores = wild_bases(z, v, v, membership, signs)
    factor = np.sqrt(cr1(count, len(v), rank)) / (v @ v)

    def p_value(null):
        delta = base_delta - null * null_delta
        star_se = factor * np.linalg.norm(base_scores - null * null_scores, axis=1)
        observed_t = abs(beta - null) / se
        return sign_probability(delta, star_se, observed_t)

    # Invert on a declared percentage-point grid, retaining separate accepted components.
    grid = np.arange(-100, 100.125, 0.25)
    accepted = grid[np.array([p_value(b / 100) for b in grid]) >= 0.05]
    segments = np.split(accepted, np.flatnonzero(np.diff(accepted) > 0.25) + 1)
    return dict(p_zero=p_value(0), sign_draws=len(signs), grid_step_pp=0.25,
                set_pp="; ".join(f"{s[0]:.2f} to {s[-1]:.2f}" for s in segments if len(s)),
                touches_grid_boundary=bool(np.isin(grid[[0, -1]], accepted).any()))


def summarize(events, name):
    events = events.reset_index(drop=True)
    z, root = weighted_design(events, FIXED)
    vectors = np.column_stack([events.post, events["any"]]) * root[:, None]
    v, y = (vectors - z @ np.linalg.lstsq(z, vectors, rcond=None)[0]).T
    denom = v @ v
    if denom < 1e-8:
        raise ValueError(f"No residual comparison in {name}")
    beta = v @ y / denom
    rank = np.linalg.matrix_rank(z) + 1
    scores = pd.Series(v * (y - beta * v) / denom)
    margins = ("target", "opening", "student_key")
    variances = {col: cluster_variance(scores, events[col], rank) for col in margins}
    intersection = cluster_variance(scores, [events.opening, events.student_key], rank)
    variances["opening_and_student"] = variances["opening"] + variances["student_key"] - intersection
    counts = events[list(margins)].nunique().to_dict()
    counts["opening_and_student"] = min(counts["opening"], counts["student_key"])
    rows, wild = [], []
    for key, variance in variances.items():
        se = np.sqrt(variance) if variance >= 0 else np.nan
        half_width = t.ppf(.975, counts[key] - 1) * se
        rows.append(dict(sample=name, cluster=key, groups=counts[key], pp=100 * beta,
                         se_pp=100 * se, low=100 * (beta - half_width),
                         high=100 * (beta + half_width)))
        if key in ("target", "opening") and 0 < se and counts[key] <= 14:
            wild.append(dict(sample=name, cluster=key, groups=counts[key],
                             **restricted_sign_test(z, v, y, events[key], rank, beta, se)))
    reference = fit(events, FIXED, "reference")
    if not np.allclose([rows[0][k] for k in ("pp", "low", "high")],
                       [reference[k] for k in ("pp", "low", "high")]):
        raise ValueError(f"Reference model mismatch in {name}")
    student = events.groupby("student_key").agg(starts=("target", "size"),
                                               departments=("opening", "nunique"))
    information = pd.Series(v ** 2 / denom).groupby(events.opening).sum()
    dependence = dict(sample=name, starts=len(events), students=len(student),
                      repeated_students=int(student.starts.gt(1).sum()),
                      cross_department_students=int(student.departments.gt(1).sum()),
                      opening_units=len(information), max_information_share=information.max(),
                      effective_opening_units=1 / np.square(information).sum())
    return rows, wild, dependence


def pathway_family(events, name):
    events = events.reset_index(drop=True)
    paths = {
        "never": "000", "only_first": "100", "only_second": "010",
        "only_third": "001", "consecutive": "011 110 111", "return": "101",
    }
    outcomes = pd.DataFrame({key: events.seq.isin(codes.split()).astype(int) for key, codes in paths.items()})
    if not outcomes.sum(axis=1).eq(1).all():
        raise ValueError("Every complete sequence must belong to exactly one path")
    # In percentage points, this is the difference between the two single-term contrasts.
    outcomes["third_minus_second"] = outcomes.only_third - outcomes.only_second
    z, root = weighted_design(events, FIXED)
    matrix = np.column_stack([events.post, outcomes]) * root[:, None]
    adjusted = matrix - z @ np.linalg.lstsq(z, matrix, rcond=None)[0]
    v, residuals = adjusted[:, 0], adjusted[:, 1:]
    denom = v @ v
    if denom < 1e-8:
        raise ValueError(f"No residual comparison in {name}")
    beta = v @ residuals / denom
    rank = np.linalg.matrix_rank(z) + 1
    membership, signs = sign_design(events.opening)
    groups = membership.shape[1]
    df = min(groups, events.student_key.nunique()) - 1
    simultaneous_t = t.ppf(1 - .025 / outcomes.shape[1], df)
    factor = np.sqrt(cr1(groups, len(events), rank)) / denom
    rows = []
    for i, key in enumerate(outcomes):
        scores = pd.Series(v * (residuals[:, i] - v * beta[i]) / denom)
        by_opening = cluster_variance(scores, events.opening, rank)
        by_person = cluster_variance(scores, events.student_key, rank)
        by_pair = cluster_variance(scores, [events.opening, events.student_key], rank)
        variance = by_opening + by_person - by_pair
        half = simultaneous_t * np.sqrt(variance) if variance >= 0 else np.nan
        delta, draws = wild_bases(z, v, residuals[:, i], membership, signs)
        p = sign_probability(delta, factor * np.linalg.norm(draws, axis=1),
                             abs(beta[i]) / np.sqrt(by_opening)) if by_opening > 0 else 1.0
        rows.append(dict(sample=name, path=key, starts=len(events), courses=events.target.nunique(),
                         opening_units=groups, pre_rate=outcomes[key][events.post.eq(0)].mean(),
                         post_rate=outcomes[key][events.post.eq(1)].mean(), pp=100 * beta[i],
                         simultaneous_low=100 * (beta[i] - half), simultaneous_high=100 * (beta[i] + half),
                         p_sign=p))
    # Holm step-down adjustment uses the same seven contrasts in each sample.
    ordered = sorted(rows, key=lambda row: row["p_sign"])
    adjusted_p = np.maximum.accumulate([min(1, (len(ordered) - i) * row["p_sign"])
                                        for i, row in enumerate(ordered)])
    for row, p in zip(ordered, adjusted_p, strict=True):
        row["p_holm"] = p
    if not np.isclose(beta[:len(paths)].sum(), 0) or not np.isclose(beta[-1], beta[3] - beta[2]):
        raise ValueError("Expected additivity in the common-weight model")
    return rows


def main():
    source, _, enrolments, catalog, _, broad_roster = load(audit=True, include_roster=True)
    main_events = eligible(construct(source))
    broad = broad_followup_anchors(catalog, enrolments, broad_roster, max_followup=3)
    visible = observed_followup(broad, 3)
    samples = {"primary": main_events, "visible_broad": eligible(visible)}
    rows, wild, dependence = [], [], []
    for name, events in samples.items():
        intervals, tests, counts = summarize(events, name)
        rows.extend(intervals)
        wild.extend(tests)
        dependence.append(counts)
        print(f"{name}: {counts['starts']} starts and {counts['opening_units']} opening units", flush=True)
    save("inference_intervals", rows)
    save("inference_sign_tests", wild)
    save("inference_dependence", dependence)
    path_samples = dict(samples, visible_same_courses=eligible(visible[visible.target.isin(main_events.target)]))
    save("inference_path_family", [row for name, events in path_samples.items()
                                  for row in pathway_family(events, name)])


if __name__ == "__main__":
    main()
