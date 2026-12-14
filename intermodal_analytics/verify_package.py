#!/usr/bin/env python3
"""Validate a completed independent INI research package."""
import argparse,hashlib,json,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root):
    m=json.loads((root/'history/refresh_manifest.json').read_text())
    r=json.loads((root/'report/report.json').read_text())
    s=json.loads((root/'statistics.json').read_text())
    assert m['latest_report_date']==r['report_date']==s['latest_report']
    assert sha(root/'history/intermodal_history.csv')==m['history_sha256']==r['history_sha256']
    assert tuple(x['railroad'] for x in r['profiles'])==CARRIERS
    assert set(s['railroads'])==set(CARRIERS)
    assert len(r['research'])==168
    assert {(x['railroad'],x['test']) for x in r['research']}=={(c,i) for c in CARRIERS for i in range(1,29)}
    assert all(x['status'] in ('ok','insufficient') for x in r['research'])
    for item in m['fetched']:
        assert sha(root/'history'/('portal_'+item['period_end']+'.json'))==item['sha256']
    path=root/'report/INI_weekly_dashboard.xlsx'
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        names=[x.attrib['name'] for x in ET.fromstring(z.read('xl/workbook.xml')).find('s:sheets',ns)]
        assert names==['Dashboard','Reporting Leads','Historical','Weekly Trends',*CARRIERS,'Research Index','Methodology']
        assert len([n for n in z.namelist() if n.startswith('xl/charts/chart') and n.endswith('.xml')])==7
    result={'status':'passed','date':r['report_date'],'mode':m['mode'],'history_sha256':m['history_sha256'],'xlsx_sha256':sha(path),'profiles':6,'tests':168,'completed':sum(x['status']=='ok' for x in r['research']),'deferred':sum(x['status']=='insufficient' for x in r['research']),'leads':len(r['leads']),'worksheets':12,'charts':7,'fetched_weeks':len(m['fetched'])}
    (root/'package_validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);verify(p.parse_args().root)
