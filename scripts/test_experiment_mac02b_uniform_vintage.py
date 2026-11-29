import unittest
from experiment_mac02b_uniform_vintage import origin,resolution,features,target,forecast,FIRST,quarter
from experiment_mac01_realtime_employment import month
class UniformTests(unittest.TestCase):
    def test_calendar(self):
        q=quarter(2003,3)
        self.assertEqual(origin(q),month(2003,5))
        self.assertEqual(resolution(q),month(2004,1))
        self.assertEqual(origin(q+2),month(2003,11))
    def test_availability(self):
        for q in range(FIRST+100,FIRST+120):
            self.assertLess(resolution(q-3),origin(q))
            self.assertGreater(resolution(q-2),origin(q))
    def test_no_later_vintage(self):
        q=quarter(2000,1)
        p={v:{t:100+(t%7)*.1 for t in range(j-8,j+3)} for j in range(FIRST,q+4) for v in (origin(j),resolution(j))}
        a=forecast(p,q)
        for v in list(p):
            if v>origin(q):p[v]={}
        self.assertEqual(a,forecast(p,q))
    def test_strict_target(self):
        q=quarter(2000,1)
        self.assertEqual(target({resolution(q):{q:99,q-1:100}},q),1)
if __name__=="__main__":unittest.main()
