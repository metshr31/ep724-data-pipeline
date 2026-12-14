#!/usr/bin/env python3
"""Independent EP724 intermodal analytics, phase 1. Standard library only.
Read legacy master/weekly XLSX files; never modify an input or deliver email.
Usage: python intermodal_analytics.py master.xlsx [weekly.xlsx ...] --out-dir ini_output
"""
import argparse
import csv
import json
import math
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree as ET

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
CARRIERS = ('BNSF', 'UP', 'CSX', 'NS', 'CN', 'CPKC', 'CP', 'KCS')
FIELDS = {(1,'Intermodal',''):'speed', (3,'Intermodal',''):'cars',
          (5,'Intermodal','Crew'):'crew', (5,'Intermodal','Locomotive power'):'power',
          (5,'Intermodal','Other'):'other', (5,'Intermodal','Total'):'holds',
          (6,'Intermodal','Loaded'):'loaded', (6,'Intermodal','Empty'):'empty',
          **{(11,v,s):f'{v.lower().rstrip("s")}_{s.lower()}'
             for v in ('Containers','Trailers') for s in ('Originated','Received','Total')}}
VOLUME = ('container_originated','trailer_originated','container_received','trailer_received')
CORE = tuple(k for k in FIELDS.values() if k not in ('container_total','trailer_total'))

def cell_value(c, strings):
    if c.get('t') == 'inlineStr':
        return ''.join(t.text or '' for t in c.iter(NS+'t'))
    v = c.find(NS+'v')
    if v is None or v.text is None: return None
    if c.get('t') == 's': return strings[int(v.text)]
    return v.text

def number(v):
    if v is None or str(v).strip().lower() in ('','na','n/a','nan','null','none','-','--','#n/a'):
        return None
    x = float(str(v).strip().replace(",", ""))
    if not math.isfinite(x) or x < 0: raise ValueError(f'Invalid observation: {v}')
    return x

def extract(path):
    """Return keyed observations and exact matched row labels; reject ambiguous rows."""
    observations, labels, dates = {}, {}, {}
    with zipfile.ZipFile(path) as z:
        strings = ([''.join(t.text or '' for t in e.iter(NS+'t'))
                    for e in ET.fromstring(z.read('xl/sharedStrings.xml'))]
                   if 'xl/sharedStrings.xml' in z.namelist() else [])
        props = ET.fromstring(z.read('xl/workbook.xml')).find(NS+'workbookPr')
        epoch = date(1904,1,1) if props is not None and props.get('date1904') in ('1','true') else date(1899,12,30)
        for _, row in ET.iterparse(z.open('xl/worksheets/sheet1.xml'), events=('end',)):
            if row.tag != NS+'row': continue
            cells = {re.match(r'[A-Z]+',c.get('r')).group():cell_value(c,strings)
                     for c in row if c.tag == NS+'c'}
            if row.get('r') == '1':
                if cells.get('E') != 'Variable' or cells.get('F') != 'Sub-Variable':
                    raise ValueError(f'{path}: unexpected legacy header')
                for col,v in cells.items():
                    if col in ('A','B','C','D','E','F') or v is None: continue
                    try: d = epoch + timedelta(days=float(v))
                    except ValueError: d = date.fromisoformat(str(v)[:10])
                    if d.weekday()!=2 or d in dates.values(): raise ValueError(f'Invalid/duplicate report Wednesday: {d}')
                    dates[col] = d
            elif cells.get('A') in CARRIERS:
                try: cat = int(float(cells.get('B') or 0))
                except ValueError: cat = 0
                field = FIELDS.get((cat,cells.get('E') or '',cells.get('F') or ''))
                if field:
                    carrier = cells['A']; key = (carrier,field)
                    if key in labels: raise ValueError(f'{path}: duplicate series {key}')
                    labels[key] = [str(row.get('r'))]+[cells.get(k) for k in 'ABCDEF']
                    for col,d in dates.items():
                        v = number(cells.get(col))
                        if v is not None: observations[(carrier,d,field)] = v
            row.clear()
    if not dates: raise ValueError(f'{path}: no report dates')
    missing = [(c,f) for c in CARRIERS for f in CORE if (c,f) not in labels]
    if missing: raise ValueError(f'{path}: missing required series: {missing}')
    return observations, labels, set(dates.values())

def ratio(n,d,scale):
    return scale*n/d if n is not None and d is not None and d>0 else None

def complete_sum(seq):
    seq=list(seq)
    return sum(seq) if all(v is not None for v in seq) else None

def write_csv(path, rows, fields):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def run(inputs, out):
    data, all_dates, sources = {}, set(), []
    for path in inputs:
        obs, labels, dates = extract(path)
        for k,v in obs.items():
            if k in data and not math.isclose(data[k],v,rel_tol=0,abs_tol=1e-9):
                raise ValueError(f'Conflicting observation {k}: {data[k]} vs {v}; resolve revisions explicitly')
            data[k]=v
        all_dates.update(dates)
        sources.append({'file':Path(path).name,'series':len(labels),'dates':len(dates),'row_map':{'/'.join(k):v for k,v in labels.items()}})
    start,end=min(all_dates),max(all_dates)
    calendar=[start+timedelta(weeks=i) for i in range((end-start).days//7+1)]
    records, summary, warnings = [], [], []
    for carrier in CARRIERS:
        rows=[]
        for d in calendar:
            r={'railroad':carrier,'report_date':d.isoformat(),**{f:data.get((carrier,d,f)) for f in FIELDS.values()}}
            r['units_handled']=complete_sum(r[k] for k in VOLUME)
            r['loaded_per_1000']=ratio(r['loaded'],r['cars'],1000)
            r['volume_total_check']='ok'
            for kind in ('container','trailer'):
                expected=complete_sum(r[kind+'_'+x] for x in ('originated','received'))
                total=r[kind+'_total']
                if expected is not None and total is not None and abs(expected-total)>1:
                    warnings.append({'railroad':carrier,'date':d.isoformat(),'metric':kind+'_total','reported':total,'sum':expected})
                    r['volume_total_check']='mismatch'
                elif expected is None or total is None:
                    if r['volume_total_check']=='ok': r['volume_total_check']='unavailable'
            if r['volume_total_check']=='mismatch': r['units_handled']=None
            r['delay_burden']=ratio(r['loaded'],r['units_handled'],7000)
            rows.append(r)
            for f in ('cars','loaded','units_handled'):
                a=[x[f] for x in rows[-4:]]
                r[f+'_4w']=mean(a) if len(a)==4 and all(v is not None for v in a) else None
            r['loaded_per_1000_4w']=ratio(r['loaded_4w'],r['cars_4w'],1000)
            r['delay_burden_4w']=ratio(r['loaded_4w'],r['units_handled_4w'],7000)
            old=rows[-53] if len(rows)>=53 else None
            expected=ratio(old['loaded_4w'],old['units_handled_4w'],r['units_handled_4w']) if old and r['units_handled_4w'] is not None else None
            r['excess_idle_cars_4w']=r['loaded_4w']-expected if expected is not None and r['loaded_4w'] is not None else None
        records.extend(rows)
        valid=[r['report_date'] for r in rows if r['loaded_per_1000'] is not None]
        summary.append({'railroad':carrier,'first_valid_ratio':min(valid,default=None),'last_valid_ratio':max(valid,default=None),
                        'valid_ratio_weeks':len(valid),'latest_ratio_4w':rows[-1]['loaded_per_1000_4w'],
                        'latest_burden_4w':rows[-1]['delay_burden_4w'],'latest_excess_idle_4w':rows[-1]['excess_idle_cars_4w']})
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/'intermodal_history.csv',records,list(records[0]))
    write_csv(out/'railroad_summary.csv',summary,list(summary[0]))
    audit={'sources':sources,'latest_report_date':end.isoformat(),'calendar_weeks':len(calendar),
           'missing_report_dates':[d.isoformat() for d in calendar if d not in all_dates],
           'total_check_warnings':warnings,'railroads':summary,
           'scope_warning':'CP, KCS and CPKC remain separate; Canadian reporting territory comparability requires validation. No cross-carrier ranking is certified.'}
    (out/'validation.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({**audit,'sources':[{k:v for k,v in x.items() if k!='row_map'} for x in sources],'total_check_warnings':len(warnings)},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('workbooks',nargs='+',type=Path)
    p.add_argument('--out-dir',type=Path,default=Path('ini_output')); args=p.parse_args()
    run(args.workbooks,args.out_dir)
