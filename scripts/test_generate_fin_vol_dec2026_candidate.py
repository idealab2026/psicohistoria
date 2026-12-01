import unittest
from datetime import datetime,timezone
from generate_fin_vol_dec2026_candidate import SHA,DEADLINE,build,check,canonical,month_index
class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.meta={"sha256":SHA,"bytes":178326,"daily_rows":26338,"last_date":"20260930","months":1203}
        self.now=datetime(2026,11,29,tzinfo=timezone.utc)
    def test_deadline(self):
        with self.assertRaises(ValueError):check(self.meta,DEADLINE)
    def test_hash(self):
        with self.assertRaises(ValueError):check(dict(self.meta,sha256="wrong"),self.now)
    def test_cutoff(self):
        t=month_index("202612")
        v={j:.001+(j%5)*.0002 for j in range(month_index("195001"),t+1)}
        d=build(v,self.meta,self.now)
        for j in range(t-2,t+1):v[j]=.5
        self.assertEqual(d,build(v,self.meta,self.now))
        self.assertEqual(len(d["variance_forecasts"]),5)
    def test_canonical(self):
        self.assertEqual(canonical({"b":1,"a":2}),b'{"a":2,"b":1}\n')
if __name__=="__main__":unittest.main()
