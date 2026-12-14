import unittest
from itertools import product
from unittest.mock import patch

import numpy as np
import pandas as pd

from analyze_destination_language_change import build_destination_status
from analyze_switch_paths import compare_destination_languages, construct, eligible, fit
from audit_switch_inference import wild_bases


class SwitchPathsTests(unittest.TestCase):
    def test_cluster_perturbation_matches_explicit_weighted_refits(self):
        design = np.column_stack([np.ones(9), np.arange(9)])
        groups = np.repeat(np.arange(3), 3)
        membership = np.eye(3)[groups]
        signs = np.array(list(product([-1., 1.], repeat=3)))
        post = np.array([0., 1., 0., 1., 0., 1., 0., 1., 1.])
        v = post - design @ np.linalg.lstsq(design, post, rcond=None)[0]
        y = np.array([1., 0., 1., 1., 0., 1., 1., 0., 1.])
        y -= design @ np.linalg.lstsq(design, y, rcond=None)[0]
        delta, scores = wild_bases(design, v, y, membership, signs)
        full_design = np.column_stack([design, post])
        for draw, sign in enumerate(signs):
            synthetic = y * sign[groups]
            coefficients = np.linalg.lstsq(full_design, synthetic, rcond=None)[0]
            residual = synthetic - full_design @ coefficients
            self.assertAlmostEqual(delta[draw], coefficients[-1])
            np.testing.assert_allclose(scores[draw], membership.T @ (v * residual), atol=1e-12)

    def test_destination_must_be_available_in_every_matched_term(self):
        starts = pd.DataFrame({"target": "X", "post": [0, 0, 1, 1], "order": [0, 2, 4, 6]})
        catalog = pd.DataFrame(
            [("complete",1,"國語"),("complete",3,"國語"),("complete",5,"英語"),("complete",7,"英語"),
             ("missing",1,"國語"),("missing",5,"英語"),("missing",7,"英語"),
             ("mixed",1,"國語"),("mixed",3,"國語"),("mixed",5,"英語"),("mixed",7,"英語"),("mixed",7,"國語")],
            columns=["course_code","order","lang"],
        ).assign(opening="D", course_name=lambda x: x.course_code, attr="選修", professional=True, solo=True)
        status = build_destination_status(starts, catalog)
        self.assertEqual(status.loc[("X", 1, "D", "complete")], "strict_to_english")
        self.assertEqual(status.loc[("X", 1, "D", "missing")], "other")
        self.assertEqual(status.loc[("X", 1, "D", "mixed")], "other")

    def test_missing_followup_is_not_an_inactive_term(self):
        events = pd.DataFrame({"role": ["target"] * 3, "bit-1": [0, np.nan, 1],
                               "bit1": [0, 1, 1], "bit2": [1, 0, np.nan],
                               "mandarin1": [0, 0, 0], "mandarin2": [1, 0, 0],
                               "supply1": [0, 1, 1], "supply2": [1, 2, 1]})
        result = construct(events, h=2)
        self.assertEqual(result.seq.tolist(), ["01", "10"])
        self.assertEqual(result.baseline.tolist(), [0, -1])
        self.assertEqual(result.delayed.tolist(), [1, 0])

    def test_course_balancing_and_calendar_identification(self):
        rows = []
        for (code, counts, successes) in [("A", [20, 10], [4, 7]), ("B", [10, 20], [3, 6]),
                                           ("C", [3, 20], [1, 11])]:
            for post, n in enumerate(counts):
                for i in range(n):
                    rows.append(dict(target=code, post=post, seq="000", student_key=len(rows),
                                     term_code=str(post), any=int(i < successes[post])))
        x = eligible(pd.DataFrame(rows))
        self.assertEqual(set(x.target), {"A", "B"})
        self.assertAlmostEqual(fit(x, [], "raw")["pp"], 25.0)
        self.assertFalse(fit(x, ["term_code"], "calendar")["estimable"])

    @patch("analyze_switch_paths.DESTINATIONS", {"A": "D"})
    def test_same_destination_and_window_denominator(self):
        x = pd.DataFrame({"student_key": [1, 2, 3], "order": [0, 0, 4], "post": [0, 0, 1], "target": "A"})
        catalog = pd.DataFrame({"course_code": "D", "order": [1, 5], "lang": ["國語", "英語"]})
        choices = pd.DataFrame({"student_key": [1, 1, 2, 3], "course_code": "D",
                                "order": [1, 1, 5, 5], "teaching_language": ["國語", "國語", "英語", "英語"]})
        result = compare_destination_languages(x, choices, catalog).set_index("post")
        self.assertEqual(result.loc[0, ["starts", "available", "took", "took_english"]].tolist(), [2, 2, 1, 0])
        self.assertEqual(result.loc[1, ["starts", "available", "took", "took_english"]].tolist(), [1, 1, 1, 1])
