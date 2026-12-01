import unittest
from experiment_mac03_gdp_employment import predict,forecast,key,FIRST,quarter,end_vintage,gdp
class IncrementalTests(unittest.TestCase):
    def test_empty_joint_uses_gdp(self):
        p,s=predict([((0,0,0,0),0)]*40,(0,0,1,1))
        self.assertEqual(p["combined"],p["gdp_only"])
        self.assertEqual(s["joint"],0)
    def test_matched_reference_unchanged(self):
        a=[((i%2,0,i%3==0,0),i%5==0) for i in range(80)]
        p,_=predict(a,(0,0,0,0))
        b=[((*k[:2],1-int(k[2]),1),y) for k,y in a]
        z,_=predict(b,(0,0,0,0))
        self.assertEqual(p["gdp_only"],z["gdp_only"])
    def test_calendar_and_feature_cutoff(self):
        q=quarter(2000,1);v=end_vintage(q-1)
        g={v:{q-2:100,q-3:99,q-6:98}}
        e={v:{v-2:100,v-5:99,v-14:95,v-1:1000}}
        a=key(g,e,q);e[v][v-1]=1
        self.assertEqual(a,key(g,e,q))
        self.assertLess(gdp.resolution(q-3),v)
        self.assertGreater(gdp.resolution(q-2),v)
    def test_probability_bounds(self):
        p,s=predict([((0,0,0,0),1)]*40,(0,0,0,0))
        self.assertTrue(all(0<x<1 for x in p.values()))
        self.assertEqual(s["joint"],40)
if __name__=="__main__":unittest.main()
