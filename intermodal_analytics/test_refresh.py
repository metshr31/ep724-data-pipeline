import csv,tempfile,unittest
from pathlib import Path
from datetime import date,timedelta
from refresh_history import ACTIVE,MAP,DATE,load,refresh,convert

class TestRefresh(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.seed=self.root/'seed.csv'
        base=date(2026,11,18); self.end=base+timedelta(weeks=3)
        fields=['railroad','report_date',*MAP,'container_total','trailer_total','units_handled','loaded_per_1000','volume_total_check','delay_burden','cars_4w','loaded_4w','units_handled_4w','loaded_per_1000_4w','delay_burden_4w','excess_idle_cars_4w']
        with self.seed.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for c in (*ACTIVE,'CP','KCS'):
                for j in range(4):
                    r={'railroad':c,'report_date':str(base+timedelta(weeks=j))}
                    if c in ACTIVE:r.update(cars=1000,loaded=10,units_handled=1000)
                    w.writerow(r)
    def tearDown(self): self.tmp.cleanup()
    def data(self,period):
        return [{DATE:str(period),'railroad_mark':'CSXT' if c=='CSX' else c,'measure_name_analytics':m,'sub_measure_analytics':s,'fact_value_analytics':1000 if k=='cars' else 250 if k.endswith(('originated','received')) else 20 if k=='loaded' else 1} for c in ACTIVE for k,(m,s) in MAP.items()]
    def test_offline(self):
        m=refresh(self.seed,self.root/'out',offline=True);self.assertEqual(m['latest_report_date'],str(self.end));self.assertEqual(m['history_sha256'],m['seed_sha256'])
    def test_backfill(self):
        requests=[]
        def f(p):requests.append(p);return self.data(p)
        m=refresh(self.seed,self.root/'out',self.end+timedelta(days=9),fetcher=f)
        self.assertEqual(requests,[self.end+timedelta(days=2),self.end+timedelta(days=9)])
        rows,_,end=load(self.root/'out/intermodal_history.csv'); self.assertEqual(end,self.end+timedelta(weeks=2));self.assertEqual(float(rows['CSX'][-1]['loaded_per_1000_4w']),15);self.assertEqual(float(rows['CSX'][-1]['delay_burden_4w']),105);self.assertEqual(rows['CP'][-1]['loaded'],'')
        self.assertEqual(len(m['fetched']),2)
    def test_bad_records(self):
        p=date(2026,12,11);d=self.data(p)
        for bad in (d[:-1],d+[d[0]], [{**d[0],DATE:'2026-12-04'},*d[1:]], [{**d[0],'fact_value_analytics':None},*d[1:]]):
            with self.assertRaises(ValueError):convert(bad,p)
    def test_fail_closed(self):
        with self.assertRaises(ValueError):refresh(self.seed,self.root/'out',self.end+timedelta(days=2),fetcher=lambda p:[])
        self.assertFalse((self.root/'out/intermodal_history.csv').exists())
if __name__=='__main__':unittest.main()
