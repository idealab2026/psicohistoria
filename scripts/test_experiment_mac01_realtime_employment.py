import unittest
import io, zipfile, importlib.util
from experiment_mac01_realtime_employment import month,vintage_header,observation,features,target,predict,open_data_workbook
class MacroTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("openpyxl"),"workbook reader optional in global tests")
    def test_date_only_metadata(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active.append(["date","EMPLOY65M1"])
        wb.active.append(["1964:12",100])
        buf=io.BytesIO();wb.save(buf);wb.close()
        changed=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as src,zipfile.ZipFile(changed,"w") as dst:
            for info in src.infolist():
                raw=src.read(info.filename)
                if info.filename=="docProps/core.xml":
                    import re
                    raw=re.sub(rb"(<dcterms:modified[^>]*>)[^<]+",rb"\g<1>2026-11-27",raw)
                dst.writestr(info,raw)
        book=open_data_workbook(changed.getvalue())
        try:
            self.assertEqual(list(book.active.values),[("date","EMPLOY65M1"),("1964:12",100)])
        finally: book.close()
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
