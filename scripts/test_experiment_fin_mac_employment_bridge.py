import unittest
from experiment_fin_mac_employment_bridge import FIRST,matched,key_at
from experiment_fin01_monthly_downside import month_index

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.t=FIRST+250
        self.values={j:(-.08 if j%7==0 else .03) for j in range(FIRST-30,self.t+3)}
        self.keys={j:(j%2,j%3==0,j%4==0,j%5==0) for j in range(FIRST,self.t+3)}
    def test_outcome_cutoff(self):
        p=matched(self.values,self.keys,self.t)
        for j in range(self.t-2,self.t+3): self.values[j]=-.8
        self.assertEqual(p,matched(self.values,self.keys,self.t))
    def test_future_keys(self):
        p=matched(self.values,self.keys,self.t)
        for j in range(self.t-2,self.t+3):
            if j!=self.t:self.keys[j]=(9,9,9,9)
        self.assertEqual(p,matched(self.values,self.keys,self.t))
    def test_macro_vintage(self):
        t=self.t;panel={t-1:{t-3:100,t-6:101,t-15:95},t:{t-3:200,t-6:100,t-15:95}}
        a=key_at(self.values,panel,t)
        panel[t][t-3]=1
        self.assertEqual(a,key_at(self.values,panel,t))
        self.assertEqual(a[2],1)
    def test_no_incremental_feature_difference(self):
        keys={j:(k[0],k[1],0,0) for j,k in self.keys.items()}
        p=matched(self.values,keys,self.t)
        self.assertEqual(p["price"],p["combined"])
        self.assertTrue(all(0<x<1 for x in p.values()))

if __name__=="__main__":unittest.main()
