import unittest
import numpy as np
from sklearn.metrics import silhouette_score
from elective_sequence_methods import hamming,weighted_pam,weighted_silhouette,run_count


class ElectiveSequenceTests(unittest.TestCase):
    def test_hamming_retains_order_and_counts_each_position(self):
        d=hamming(['1111','1011','1000','0001'])
        self.assertEqual(d[0,1],1)
        self.assertEqual(d[0,2],3)
        self.assertEqual(d[2,3],2)
        self.assertTrue((np.diag(d)==0).all())

    def test_weighted_silhouette_matches_full_learner_expansion(self):
        seq=['0000','0001','1110','1111'];w=np.array([4,3,5,2]);d=hamming(seq)
        medoids,labels,cost=weighted_pam(d,w,2)
        idx=np.repeat(np.arange(4),w)
        expected=silhouette_score(d[np.ix_(idx,idx)],np.repeat(labels,w),metric='precomputed')
        self.assertAlmostEqual(weighted_silhouette(d,w,labels),expected)
        self.assertAlmostEqual(cost,float(w@d[:,medoids].min(axis=1)))

    def test_pam_converges_with_no_improving_single_swap(self):
        d=hamming(['000','001','010','100','101','111']);w=np.array([8,2,3,1,5,7])
        medoids,labels,cost=weighted_pam(d,w,2)
        for slot in range(2):
            for candidate in set(range(6))-set(medoids):
                trial=medoids.copy();trial[slot]=candidate
                self.assertGreaterEqual(float(w@d[:,trial].min(axis=1))+1e-8,cost)

    def test_reentry_excludes_first_entry(self):
        self.assertEqual(max(0,run_count('00110000')-1),0)
        self.assertEqual(max(0,run_count('10110000')-1),1)


if __name__=='__main__':unittest.main()
