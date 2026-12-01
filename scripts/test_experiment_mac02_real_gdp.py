import unittest
from experiment_mac02_real_gdp import quarter,end_vintage,vintage_header,observation,features,target,forecast,predict
from experiment_mac01_realtime_employment import month

class GDPTests(unittest.TestCase):
    def test_calendar(self):
        q=quarter(2024,4)
        self.assertEqual(end_vintage(q),month(2024,12))
        self.assertEqual(end_vintage(q+1),month(2025,3))
        self.assertEqual(vintage_header("ROUTPUT65M8"),month(1965,8))
        self.assertEqual(observation("1990:Q1"),quarter(1990,1))
    def test_target_fixed_vintage(self):
        q=quarter(2000,1)
        p={end_vintage(q+1):{q:99,q-1:100},end_vintage(q+2):{q:101,q-1:100}}
        self.assertEqual(target(p,q),1)
    def test_feature_cutoff(self):
        q=quarter(2000,1)
        p={end_vintage(q-1):{q-2:100,q-3:101,q-6:95,q-1:200}}
        a=features(p,q);p[end_vintage(q-1)][q-1]=1
        self.assertEqual(a,features(p,q))
    def test_no_same_origin_resolution(self):
        q=quarter(2000,1)
        p={end_vintage(j):{t:100+(t%7)*.1 for t in range(j-8,j+1)} for j in range(quarter(1969,4),q+3)}
        a=forecast(p,q)
        for t in range(q-1,q+3):
            if t==q-1:p[end_vintage(t)][q-1]=1
            else:p[end_vintage(t)]={}
        self.assertEqual(a,forecast(p,q))
    def test_empty_group_shrinkage(self):
        p=predict([((0,0),0)]*40,(1,1))
        self.assertEqual(p["joint"],p["recent"])
if __name__=="__main__":unittest.main()
