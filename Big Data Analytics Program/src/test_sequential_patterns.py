import unittest
from collections import Counter
from itertools import combinations

from sequential_pattern_methods import (prefixspan,compressed_sequences,support_counts,closed_patterns)




class SequentialPatternTests(unittest.TestCase):
    def test_matches_independent_exhaustive_subsequence_oracle(self):
        sequences=[tuple('PNPN'),tuple('PPNN'),tuple('FNNP'),tuple('PNPN')]
        expected=Counter()
        for seq in sequences:
            patterns={tuple(seq[i] for i in ids) for n in range(1,len(seq)+1) for ids in combinations(range(len(seq)),n)}
            expected.update(patterns)
        actual=prefixspan(sequences,min_support=2,max_length=4)
        self.assertEqual(actual,{p:n for p,n in expected.items() if n>=2})

    def test_repeated_occurrences_count_one_learner(self):
        self.assertEqual(prefixspan([tuple('PPPP'),tuple('NNNN')])[('P',)],1)

    def test_frequency_compression_preserves_support(self):
        sequences=[tuple('PNPN')]*7+[tuple('PPNN')]*3
        seq,w=compressed_sequences(sequences)
        self.assertEqual(prefixspan(sequences,min_support=2),prefixspan(seq,w,min_support=2))

    def test_free_contiguous_and_anchored_have_different_meanings(self):
        seq=[tuple('PNUP'),tuple('NPNP'),tuple('PNPN')]
        result=support_counts(seq,tuple('PNP'))
        self.assertEqual(result,{'support':3,'contiguous_support':2,'anchored_support':1})

    def test_closed_filter_removes_equal_support_subpattern(self):
        patterns=prefixspan([tuple('PNP')]*4+[tuple('PNN')]*3)
        closed=closed_patterns(patterns)
        self.assertNotIn(('P',),closed)
        self.assertIn(tuple('PNP'),closed)

if __name__ == '__main__':
    unittest.main()
