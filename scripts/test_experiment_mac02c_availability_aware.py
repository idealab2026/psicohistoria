import unittest
from experiment_mac02c_availability_aware import select_vintage,feature,forecast,target,quarter,end_vintage,resolution,FIRST
class AvailabilityTests(unittest.TestCase):
    def test_select_latest_complete(self):
        q=quarter(2004,1);v=end_vintage(q-1)
        p={v:{q-3:99,q-6:98},v-1:{q-2:100,q-3:99,q-6:98},v-2:{q-2:90,q-3:99,q-6:98},v+1:{q-2:1000,q-3:99,q-6:98}}
        self.assertEqual(select_vintage(p,q),v-1)
        self.assertEqual(feature(p,q,v-1),(0,0))
        p[v-1][q-2]=50
        self.assertEqual(select_vintage(p,q),v-1)
    def test_no_complete_vintage(self):
        q=quarter(2004,1);v=end_vintage(q-1)
        with self.assertRaises(ValueError):select_vintage({v:{q-2:100},v-1:{q-3:99},v-2:{q-6:98}},q)
    def test_temporal_cutoff(self):
        q=quarter(2000,1)
        p={v:{t:100+(t%7)*.1 for t in range(j-8,j+3)} for j in range(FIRST,q+4) for v in (*range(end_vintage(j-1)-2,end_vintage(j-1)+1),resolution(j))}
        a=forecast(p,q)
        for v in list(p):
            if v>end_vintage(q-1):p[v]={}
        self.assertEqual(a,forecast(p,q))
    def test_fixed_target(self):
        q=quarter(2000,1)
        self.assertEqual(target({resolution(q):{q:99,q-1:100}},q),1)
if __name__=="__main__":unittest.main()
