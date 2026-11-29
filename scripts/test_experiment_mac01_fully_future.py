import unittest
from experiment_mac01_fully_future import FIRST,forecast,target
class FutureTests(unittest.TestCase):
    def test_strict_target(self):
        v=FIRST+250
        panel={v+5:{v:100,v+3:99,v-1:98},v+4:{v:100,v+3:101},v+6:{v:100,v+3:103}}
        self.assertEqual(target(panel,v),1)
        panel[v+5][v+3]=100
        self.assertEqual(target(panel,v),0)
    def test_no_unresolved_training_vintage(self):
        v=FIRST+250
        panel={j:{t:100+((t%7)*.1) for t in range(j-16,j)} for j in range(FIRST,v+6)}
        p=forecast(panel,v)
        for j in range(v+1,v+6): panel[j]={}
        panel[v][v-1]=1
        self.assertEqual(p,forecast(panel,v))
    def test_probabilities(self):
        v=FIRST+250
        panel={j:{t:100 for t in range(j-16,j)} for j in range(FIRST,v+1)}
        self.assertTrue(all(0<x<1 for x in forecast(panel,v).values()))
if __name__=="__main__":unittest.main()
