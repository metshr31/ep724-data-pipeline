#!/usr/bin/env python3
"""Independent INI portal retrieval and historical reconstruction. No email or source writes."""
import argparse,csv,hashlib,json,math,os,time
from datetime import date,timedelta
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from zoneinfo import ZoneInfo
from datetime import datetime

BASE='https://opendata.stb.gov/api/explore/v2.1/catalog/datasets/ep724-public-data'
DATE='report_period_end_date_analytics'
ACTIVE=('BNSF','UP','CSX','NS','CN','CPKC')
CARRIERS=ACTIVE+('CP','KCS')
MAP={k:(v,'Intermodal') for k,v in {
    'speed':'average_train_speed','cars':'average_cars_on_line',
    'crew':'average_trains_holding_crew','power':'average_trains_holding_locomotive',
    'other':'average_trains_holding_other','holds':'average_trains_holding_total',
    'loaded':'average_count_loaded_cars_not_moved_48hrs','empty':'average_count_empty_cars_not_moved_48hrs'}.items()}
MAP.update({f'{k}_{s}':('carloads_'+s,k.title()+'s') for k in ('container','trailer') for s in ('originated','received')})
FIELDS=tuple(MAP)+('container_total','trailer_total')
VOLUME=('container_originated','container_received','trailer_originated','trailer_received')

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def number(v):
    if v in (None,''): return None
    x=float(v)
    if not math.isfinite(x) or x<0: raise ValueError('Invalid numeric value')
    return x

def get(endpoint,**params):
    headers={'Accept':'application/json','User-Agent':'INI-research/1.0'}
    if os.getenv('STB_API_KEY'): headers['Authorization']='Apikey '+os.environ['STB_API_KEY']
    for attempt in range(4):
        try:
            with urlopen(Request(BASE+endpoint+'?'+urlencode(params),headers=headers),timeout=90) as r: return json.load(r)
        except HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==3: raise RuntimeError(f'STB HTTP {e.code}') from None
        except (URLError,TimeoutError):
            if attempt==3: raise RuntimeError('STB connection failed') from None
        time.sleep(2**attempt)

def fetch(period):
    where=f"{DATE} = date'{period.isoformat()}'"
    count=get('/records',where=where,limit=1)['total_count']
    if not isinstance(count,int) or count<=0: raise ValueError(f'No published records for {period}')
    data=get('/exports/json',where=where,limit=-1)
    if not isinstance(data,list) or len(data)!=count: raise ValueError(f'Incomplete export for {period}')
    return data

def convert(data,period):
    ix={}
    for r in data:
        if str(r[DATE])[:10]!=period.isoformat(): raise ValueError('Mixed API reporting periods')
        k=tuple(r[x] for x in ('railroad_mark','measure_name_analytics','sub_measure_analytics'))
        if k in ix: raise ValueError(f'Duplicate API observation {k}')
        v=r['fact_value_analytics']; ix[k]=v
    result={}
    for c in ACTIVE:
        mark='CSXT' if c=='CSX' else c
        row={}
        for field,(metric,sub) in MAP.items():
            v=ix.get((mark,metric,sub))
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0:
                raise ValueError(f'Missing or invalid required field: {c}/{field}/{period}')
            row[field]=v
        if row['cars']<=0 or sum(row[k] for k in VOLUME)<=0: raise ValueError(f'Invalid denominator: {c}/{period}')
        for kind in ('container','trailer'): row[kind+'_total']=row[kind+'_originated']+row[kind+'_received']
        result[c]=row
    return result

def append(rows,report,values):
    for c in CARRIERS:
        raw=values.get(c,{})
        r={'railroad':c,'report_date':report.isoformat(),**{f:raw.get(f) for f in FIELDS}}
        r['units_handled']=sum(raw[k] for k in VOLUME) if raw else None
        r['loaded_per_1000']=1000*r['loaded']/r['cars'] if raw else None
        r['volume_total_check']='ok' if raw else 'unavailable'
        r['delay_burden']=7000*r['loaded']/r['units_handled'] if raw else None
        seq=rows[c]; seq.append(r)
        for f in ('cars','loaded','units_handled'):
            a=[number(x.get(f)) for x in seq[-4:]]
            r[f+'_4w']=mean(a) if len(a)==4 and None not in a else None
        def ratio(n,d,scale): return scale*n/d if n is not None and d is not None and d>0 else None
        r['loaded_per_1000_4w']=ratio(r['loaded_4w'],r['cars_4w'],1000)
        r['delay_burden_4w']=ratio(r['loaded_4w'],r['units_handled_4w'],7000)
        old=seq[-53] if len(seq)>=53 else None
        exp=ratio(number(old['loaded_4w']),number(old['units_handled_4w']),r['units_handled_4w']) if old and r['units_handled_4w'] is not None else None
        r['excess_idle_cars_4w']=r['loaded_4w']-exp if exp is not None and r['loaded_4w'] is not None else None

def load(seed):
    rows={c:[] for c in CARRIERS}
    with seed.open(newline='',encoding='utf-8') as f:
        reader=csv.DictReader(f); fields=reader.fieldnames
        for r in reader: rows[r['railroad']].append(r)
    calendars=[]
    for c,seq in rows.items():
        seq.sort(key=lambda r:r['report_date']); ds=[date.fromisoformat(r['report_date']) for r in seq]
        if not ds or any(d.weekday()!=2 for d in ds) or any(b-a!=timedelta(weeks=1) for a,b in zip(ds,ds[1:])): raise ValueError(f'Invalid seed calendar {c}')
        calendars.append(ds)
    if any(ds!=calendars[0] for ds in calendars): raise ValueError('Carrier calendars differ')
    return rows,fields,calendars[0][-1]

def refresh(seed,out,through=None,offline=False,fetcher=fetch):
    if out.exists() and any(out.iterdir()): raise ValueError('Use a fresh analytics output directory')
    out.mkdir(parents=True,exist_ok=True)
    rows,fields,last=load(seed); original=last; fetched=[]
    if offline:
        if through is not None: raise ValueError('Offline mode cannot request a live period')
    else:
        if through is None:
            today=datetime.now(ZoneInfo('America/New_York')).date(); w=today-timedelta(days=(today.weekday()-2)%7); through=w-timedelta(days=5)
        if through.weekday()!=4: raise ValueError('Through date must be Friday')
        target=through+timedelta(days=5)
        if target<last or (target-last).days>7*156: raise ValueError('Target predates seed or backfill exceeds 156 weeks')
        while last<target:
            report=last+timedelta(weeks=1); period=report-timedelta(days=5)
            data=fetcher(period); values=convert(data,period)
            raw=out/f'portal_{period}.json'; raw.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
            append(rows,report,values); fetched.append({'period_end':str(period),'report_date':str(report),'records':len(data),'sha256':digest(raw)}); last=report
    path=out/'intermodal_history.csv'
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(r for seq in rows.values() for r in seq)
    manifest={'mode':'snapshot' if offline else 'live','seed_sha256':digest(seed),'seed_report_date':str(original),'latest_report_date':str(last),'history_sha256':digest(path),'fetched':fetched,'history_policy':'Rebuild from read-only seed; fetch all subsequent weeks; no historical revisions applied; API totals calculated from components.'}
    (out/'refresh_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n'); print(json.dumps(manifest,indent=2)); return manifest

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('seed',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--through',type=date.fromisoformat);p.add_argument('--offline',action='store_true');a=p.parse_args();refresh(a.seed,a.out,a.through,a.offline)
if __name__=='__main__': main()
