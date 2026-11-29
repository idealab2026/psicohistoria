import unittest
from experiment_fin01_volatility import predict,month_index

class LagTests(unittest.TestCase):
    def test_lag3_future(self):
        t=month_index("199001")
        v={j:.001+(j%5)*.0002 for j in range(month_index("195001"),t+3)}
        p=predict(v,t,3)
        for j in range(t-2,t+3):v[j]=.5
        self.assertEqual(p,predict(v,t,3))
        self.assertNotEqual(p,predict(v,t,2))
    def test_default_preserved(self):
        t=month_index("199001")
        v={j:.001+(j%5)*.0002 for j in range(month_index("195001"),t)}
        self.assertEqual(predict(v,t),predict(v,t,2))
if __name__=="__main__":unittest.main()
