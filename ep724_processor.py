"""Download the latest STB EP724 reporting week and append it to the legacy master."""
import argparse, csv, datetime as dt, json, math, os, re, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
BASE = 'https://opendata.stb.gov/api/explore/v2.1/catalog/datasets/ep724-public-data'
DATE = 'report_period_end_date_analytics'
EPOCH = dt.date(1899, 12, 30)
SHEET = 'xl/worksheets/sheet1.xml'
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
ROW_RE = re.compile(rb'<row r="(\d+)"[^>]*>.*?</row>', re.S)
CELL_RE = re.compile(rb'<c\s+r="([A-Z]+)(\d+)"[^>]*?(?:/>|>.*?</c>)', re.S)

def col(n):
    out = ''
    while n:
        n, r = divmod(n-1, 26); out = chr(65+r)+out
    return out

class WeekNotPublished(ValueError):
    """The requested Friday has no records in the portal yet."""


def get_records(week=None):
    session = requests.Session()
    session.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=2, status_forcelist=[429,500,502,503,504], allowed_methods=['GET'])))
    if os.getenv('STB_API_KEY'): session.headers['Authorization'] = 'Apikey '+os.environ['STB_API_KEY']
    def get(endpoint, **params):
        r = session.get(BASE+endpoint, params=params, timeout=(15,120))
        if not r.ok:
            # Avoid logging request headers or credentials.
            raise RuntimeError(f'STB API {endpoint}: HTTP {r.status_code}; {r.text[:1000]}')
        return r.json()
    if week is None:
        result = get('/records', select=DATE, order_by=DATE+' desc', limit=1)['results']
        week = result[0][DATE][:10]
    week = dt.date.fromisoformat(week).isoformat()
    where = f"{DATE} = date'{week}'"
    print(f'STB reporting period end: {week}', flush=True)
    expected = get('/records', where=where, limit=1)['total_count']
    if expected == 0:
        raise WeekNotPublished(f'No EP724 API records for week ending {week}')
    data = get('/exports/json', where=where, limit=-1)
    print(f'STB weekly records: expected {expected}, downloaded {len(data)}', flush=True)
    if not isinstance(data,list) or len(data)!=expected or not data: raise ValueError(f'Incomplete API export: expected {expected}, received {len(data)}')
    return data

def mapping():
    with (ROOT/'row_crosswalk.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    if [int(x['row']) for x in rows]!=list(range(2,3840)): raise ValueError('Crosswalk row sequence changed')
    return rows

def convert(data, rows):
    dates={d[DATE][:10] for d in data}
    if len(dates)!=1: raise ValueError('Expected exactly one reporting week')
    week=dt.date.fromisoformat(dates.pop())
    if week.weekday()!=4: raise ValueError('Unexpected non-Friday period end')
    ix={}
    for d in data:
        key=tuple(d[k] for k in ('railroad_mark','measure_name_analytics','sub_measure_analytics'))
        if key in ix: raise ValueError(f'Duplicate observation {key}')
        v=d['fact_value_analytics']
        if v is not None and (not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v)): raise ValueError(f'Invalid numeric value: {key}')
        ix[key]=v
    values={}; warnings=[]; critical=[]; used=set(); passed=0
    for x in rows:
        n=int(x['row']); mode=x['mode']; v=None
        if mode in ('direct','sum'):
            k=tuple(x[a] for a in ('railroad_mark','measure_name_analytics','sub_measure_analytics'))
            keys=[k] if mode=='direct' else [k,(k[0],'carloads_received',k[2])]
            used.update(keys)
            nums=[ix.get(k) for k in keys]
            if all(a is not None for a in nums): v=sum(nums) if mode=='sum' else nums[0]
            else: warnings.append({'row':n,'reason':'missing or nonnumeric source','keys':keys})
        elif mode=='unmapped': warnings.append({'row':n,'reason':'unmapped legacy series'})
        elif mode!='blank': raise ValueError(f'Unknown mode {mode}')
        if x['critical']=='1':
            if v is None: critical.append(n)
            else: passed+=1
        values[n]=v
    report={'period_end':week.isoformat(),'report_date':(week+dt.timedelta(days=5)).isoformat(),'source_records':len(data),'critical_passed':passed,'critical_missing':critical,'filled_rows':sum(v is not None for v in values.values()),'blank_rows':sum(v is None for v in values.values()),'warnings':warnings,'unmapped_source_keys':[list(k) for k in sorted(set(ix)-used)]}
    return week+dt.timedelta(days=5),values,report

def cell_value(c,strings):
    if c is None: return ''
    v=c.find(NS+'v')
    if v is None: return ''
    if c.get('t')=='s': return strings[int(v.text)]
    return v.text or ''

def read_master(path,rows):
    with zipfile.ZipFile(path) as z:
        book=ET.fromstring(z.read('xl/workbook.xml'))
        sheets=book.find(NS+'sheets')
        if len(sheets)!=1 or sheets[0].get('name')!='Sheet1': raise ValueError('Unexpected workbook layout')
        props=book.find(NS+'workbookPr')
        if props is not None and props.get('date1904') in ('1','true'): raise ValueError('Unexpected Excel date system')
        strings=[''.join(t.text or '' for t in si.iter(NS+'t')) for si in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        xml=z.read(SHEET)
    matches=list(ROW_RE.finditer(xml))
    if len(matches)!=3839 or [int(m[1]) for m in matches]!=list(range(1,3840)): raise ValueError('Legacy row structure changed')
    def cells(m):
        return {c.get('r'):c for c in ET.fromstring(b'<root xmlns="'+NS[1:-1].encode()+b'" xmlns:x14ac="http://schemas.microsoft.com/office/spreadsheetml/2009/9/ac">'+m.group()+b'</root>')[0]}
    header=cells(matches[0]); dates=[]
    for n in range(7,len(header)+1): dates.append(EPOCH+dt.timedelta(days=int(cell_value(header[col(n)+'1'],strings))))
    if any(b-a!=dt.timedelta(days=7) for a,b in zip(dates,dates[1:])): raise ValueError('Master weekly date sequence changed')
    # Inspect the six identifying cells only, not millions of historical observations.
    for x,m in zip(rows,matches[1:]):
        n=x['row']; snippet=m.group(); first=[]
        for cc in CELL_RE.finditer(snippet):
            if len(first)==6: break
            e=ET.fromstring(cc.group()); e.tag=NS+'c'; v=e.find('v')
            if v is not None: v.tag=NS+'v'
            first.append((cc[1].decode(),cell_value(e,strings)))
        expected=[x[k] for k in ('legacy_railroad','category','sub_category','measure','variable','sub_variable')]
        if [k for k,v in first]!=list('ABCDEF') or [v for k,v in first]!=expected: raise ValueError(f'Row {n} identifiers differ from crosswalk: {first!r} vs {expected!r}')
    return xml,dates,strings

def append_master(path,xml,dates,report_date,values):
    last=6+len(dates); old=col(last); new=col(last+1)
    if report_date-dates[-1]!=dt.timedelta(days=7): raise ValueError('Latest week is not the next missing week; use --week to backfill in chronological order')
    def add(m):
        n=int(m[1]); raw=m.group(); prev=re.search(rb'<c r="'+old.encode()+str(n).encode()+rb'"([^>]*?)(?:/?>)',raw)
        if prev is None: raise ValueError(f'Missing previous style cell {old}{n}')
        style=re.search(rb'\bs="(\d+)"',prev[1]); attr=b' s="'+style[1]+b'"' if style else b''
        v=(report_date-EPOCH).days if n==1 else values[n]
        cell=b'<c r="'+new.encode()+str(n).encode()+b'"'+attr
        cell+=b'/>' if v is None else b'><v>'+str(v).encode()+b'</v></c>'
        raw=re.sub(rb'spans="1:'+str(last).encode()+rb'"',b'spans="1:'+str(last+1).encode()+b'"',raw,count=1)
        return raw[:-6]+cell+b'</row>'
    updated=ROW_RE.sub(add,xml)
    updated=updated.replace(b'<dimension ref="A1:'+old.encode()+b'3839"/>',b'<dimension ref="A1:'+new.encode()+b'3839"/>',1)
    updated=re.sub(rb'(<col min="\d+" max=")'+str(last).encode()+rb'(")',lambda m:m[1]+str(last+1).encode()+m[2],updated,count=1)
    if updated==xml: raise ValueError('No change produced')
    tmp=path.with_suffix('.tmp.xlsx')
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp,'w') as dst:
        for item in src.infolist(): dst.writestr(item,updated if item.filename==SHEET else src.read(item.filename))
    os.replace(tmp,path)
    return new

def main():
    p=argparse.ArgumentParser(); p.add_argument('--master',type=Path,default=ROOT/'EP724 Master.xlsx'); p.add_argument('--input',type=Path); p.add_argument('--week'); p.add_argument('--validate-only',action='store_true'); args=p.parse_args()
    out=ROOT/'output'; out.mkdir(exist_ok=True); marker=out/'delivery.json'; marker.unlink(missing_ok=True)
    data=json.loads(args.input.read_text(encoding='utf-8')) if args.input else get_records(args.week)
    rows=mapping(); date,values,report=convert(data,rows); xml,dates,strings=read_master(args.master,rows)
    (out/'validation.json').write_text(json.dumps(report,indent=2))
    if report['critical_missing']: raise ValueError(f"Critical intermodal rows missing: {report['critical_missing']}")
    if date in dates:
        # Compare the overlapping week; never overwrite a historical column.
        c=col(dates.index(date)+7); diffs=[]; compared=0; critical_diffs=[]
        for m,x in zip(list(ROW_RE.finditer(xml))[1:],rows):
            n=int(x['row']); match=re.search(rb'<c r="'+c.encode()+str(n).encode()+rb'"[^>]*?(?:/>|>.*?</c>)',m.group()); old=''
            if match:
                e=ET.fromstring(match.group()); e.tag=NS+'c'; v=e.find('v')
                if v is not None: v.tag=NS+'v'
                old=cell_value(e,strings)
            new=values[n]
            if x['mode'] not in ('direct','sum'): continue
            compared+=1
            try: equal=(new is None and old in ('','N/A','NR','-','nan')) or (new is not None and math.isclose(float(old),new,rel_tol=1e-9,abs_tol=1e-8))
            except (ValueError,TypeError): equal=False
            if not equal:
                diffs.append({'cell':c+str(n),'old':old,'new':new,'critical':x['critical']=='1'})
                if x['critical']=='1': critical_diffs.append(n)
        report.update({'comparison_rows':compared,'differences':diffs,'critical_differences':critical_diffs,'status':'already_present'})
        (out/'validation.json').write_text(json.dumps(report,indent=2)); print(f'{date}: {compared} rows compared, {len(diffs)} differences, {len(critical_diffs)} critical');
        if critical_diffs: raise ValueError('Existing intermodal values differ; review validation.json')
        return
    if date<dates[-1]: raise ValueError('Source week predates master and is not in master')
    if args.validate_only: raise ValueError('Validation-only requires a week already in master')
    # Never quietly skip a week even if the API publishes a newer one.
    newcol=append_master(args.master,xml,dates,date,values)
    report.update({'status':'appended','new_column':newcol}); (out/'validation.json').write_text(json.dumps(report,indent=2))
    marker.write_text(json.dumps({'file':str(args.master.resolve()),'report_date':date.isoformat(),'critical_passed':report['critical_passed'],'filled_rows':report['filled_rows'],'blank_rows':report['blank_rows']}))
    print(f'Appended {date} in {newcol}; {report["critical_passed"]} critical rows passed')

if __name__=='__main__': main()
