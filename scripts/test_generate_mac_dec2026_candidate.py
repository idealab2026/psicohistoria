import unittest
from datetime import datetime,timezone
from generate_mac_dec2026_candidate import SOURCE_SHA,SOURCE_BYTES,DEADLINE,ORIGIN,build,canonical,check_source
from experiment_mac01_fully_future import FIRST

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.meta={"sha256":SOURCE_SHA,"bytes":SOURCE_BYTES,"url":"https://www.philadelphiafed.org/example.xlsx"}
        self.now=datetime(2026,11,29,tzinfo=timezone.utc)
    def test_deadline(self):
        with self.assertRaisesRegex(ValueError,"deadline"):check_source(self.meta,DEADLINE)
    def test_source_hash(self):
        with self.assertRaisesRegex(ValueError,"source identity"):check_source(dict(self.meta,sha256="wrong"),self.now)
    def test_cutoff_and_determinism(self):
        panel={j:{t:100+((t%7)*.1) for t in range(j-16,j)} for j in range(FIRST,ORIGIN+1)}
        d=build(panel,self.meta,self.now)
        panel[ORIGIN][ORIGIN-1]=1
        self.assertEqual(d,build(panel,self.meta,self.now))
        self.assertEqual(d["target_end"],"2027-02-28")
        self.assertTrue(all(0<x<1 for x in d["probabilities"].values()))
    def test_canonical(self):
        self.assertEqual(canonical({"b":1,"a":2}),b'{"a":2,"b":1}\n')
if __name__=="__main__":unittest.main()
