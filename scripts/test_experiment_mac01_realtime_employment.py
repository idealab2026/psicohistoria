import unittest
from experiment_mac01_realtime_employment import month,vintage_header,observation,features,target,predict
class MacroTests(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(month(2025,1)-month(2024,12),1)
        self.assertEqual(vintage_header("EMPLOY65M1"),month(1965,1))
        self.assertEqual(vintage_header("EMPLOY25M12"),month(2025,12))
        self.assertEqual(observation("1990:M1"),month(1990,1))
    def test_target_fixed_vintage(self):
        v=month(2000,1)
        panel={v+4:{v-1:100,v+2:99},v+5:{v-1:100,v+2:101}}
        self.assertEqual(target(panel,v),1)
    def test_features_cutoff(self):
        v=month(2000,1)
        panel={v:{v-2:100,v-5:101,v-14:95,v-1:200}}
        a=features(panel,v);panel[v][v-1]=1
        self.assertEqual(a,features(panel,v))
    def test_shrinkage(self):
        p=predict([((0,0),0)]*120,(1,1))
        self.assertEqual(p["joint"],p["recent"])
        self.assertTrue(all(0<x<1 for x in p.values()))
if __name__=="__main__": unittest.main()
