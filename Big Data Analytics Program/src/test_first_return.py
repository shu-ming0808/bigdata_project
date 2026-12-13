import unittest

import pandas as pd

from analyze_first_return import anchored_patterns, first_returns


class ReturnPathTests(unittest.TestCase):
    def test_events_denominators_and_censoring(self):
        freq = pd.DataFrame({"pattern": ["00000000", "00000001", "00000010",
                                         "10010010", "11001000"], "n": [5, 3, 4, 2, 7]})
        fixed, risk, _ = first_returns(freq)
        self.assertEqual(fixed.iloc[0][["observable","ever_returned"]].tolist(), [13,7])
        self.assertEqual(fixed.iloc[2][["observable","immediate","delayed","not_yet"]].tolist(), [9,7,2,0])
        self.assertEqual(risk.iloc[2][["at_risk","first_returns"]].tolist(), [2,2])
        motifs = anchored_patterns(freq, min_support=1).set_index("pattern")
        self.assertEqual(motifs.loc["1001","anchored_support"], 2)

    def test_missing_term_is_not_no_selection(self):
        with self.assertRaises(ValueError):
            first_returns(pd.DataFrame({"pattern":["101?1000"], "n":[1]}))
