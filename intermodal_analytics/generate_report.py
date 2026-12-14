#!/usr/bin/env python3
"""INI Phase 5: standalone descriptive reporting; no downloads, email or scheduling."""
import argparse,csv,hashlib,html,json,math
from datetime import date,timedelta
from pathlib import Path
from statistics import median,mean

CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')
FIELDS=('cars_4w','loaded_4w','units_handled_4w','loaded_per_1000_4w','delay_burden_4w','excess_idle_cars_4w')
SOURCE='https://opendata.stb.gov/explore/assets/ep724-public-data/'
NOTES=[('Scope','Intermodal-specific EP724 data only. Each carrier is compared with its own history.'),('Time','Dates are Wednesday report labels; service and volume reporting periods differ.'),('Equipment index','1,000 x mean daily loaded stationary cars / mean daily intermodal cars on line; complete four-week windows. Different source populations: not a literal share of loaded inventory.'),('Delay burden','7,000 x mean daily loaded stationary cars / mean weekly units handled. Snapshot-based stationary railcar-days proxy per 1,000 handled units, not shipment delays or measured duration.'),('Units handled','Containers and trailers originated plus received; not unique shipments.'),('Historical reference','Nearest Wednesday to the report month/day in each earlier year, within three days. Medians exclude the current year; alternate excludes 2020–21, retains 2022. At least three prior complete windows required for seasonal leads.'),('Trend','Current four weeks compared with preceding nonoverlapping four weeks. YoY compares nearest prior calendar-year window.'),('Lead rules','Editorial screening only: burden >=25% above non-pandemic median (at least three prior windows), >=20% deterioration/improvement vs prior four weeks, or worst seasonal reading since an earlier year (at least three prior windows). No causal inference.'),('Research','All 28 tests remain experimental. No automatically released probabilities, model forecasts or alarm notifications. CSX XGBoost shadow candidate only; Phase 4 requires prospective testing.'),('Canadian scope','CN and CPKC: geographic numerator/denominator comparability unverified. CPKC combined history begins May 2025; no splicing or cross-carrier ranking.'),('CSX outage','Report dated 2026-11-04 contains incomplete data (Oct 27–29 missing); any four-week window including it is flagged as reported and withheld from automated leads.'),('Missingness','Blank means unavailable, not zero. Quarantined volume mismatches remain missing. Historical statistics exclude unavailable windows.'),('Sources',SOURCE),('Rules','https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol9/xhtml/CFR-2025-title49-vol9-part1250.html'),('Reporting notices','https://www.stb.gov/reports-data/rail-service-data/')]

def num(x):
    try: v=float(x); return v if math.isfinite(v) else None
    except (ValueError,TypeError): return None

def pct(a,b): return a/b-1 if a is not None and b is not None and b>0 else None

def avg(rows,k):
    vals=[num(r.get(k)) for r in rows]; return mean(vals) if len(vals)==4 and None not in vals else None

def affected(c,d): return c=='CSX' and d-timedelta(weeks=3)<=date(2026,11,4)<=d

def prior_dates(d,years):
    for y in years:
        try: anchor=d.replace(year=y)
        except ValueError: anchor=d.replace(year=y,day=28)
        yield anchor+timedelta(days=(2-anchor.weekday()+3)%7-3)

def build(history,stats_path=None):
    groups={c:{} for c in CARRIERS}
    with history.open(newline='',encoding='utf-8') as f:
        for r in csv.DictReader(f):
            c=r['railroad']; d=date.fromisoformat(r['report_date'])
            if c not in groups: continue
            if d.weekday()!=2 or d in groups[c]: raise ValueError('Duplicate or invalid Wednesday')
            groups[c][d]=r
    latest=max(d for g in groups.values() for d in g)
    stats=json.loads(stats_path.read_text()) if stats_path else None
    if stats and stats['latest_report']!=latest.isoformat(): raise ValueError('Stale statistics: report dates differ')
    out={'report_date':latest.isoformat(),'history_sha256':hashlib.sha256(history.read_bytes()).hexdigest(),'source':SOURCE,'profiles':[],'historical':[],'trends':[],'leads':[],'research':[],'notes':NOTES}
    for c,g in groups.items():
        def metric(d,k): return num(g.get(d,{}).get(k))
        def window(d): return [g.get(d-timedelta(weeks=i),{}) for i in range(4)]
        current={k:metric(latest,k) for k in FIELDS}
        d0=next(prior_dates(latest,[latest.year-1])); past=[d for d in prior_dates(latest,range(min(g).year,latest.year)) if d in g]
        eligible=[d for d in past if not affected(c,d)]
        hist={k:[(d,metric(d,k)) for d in eligible if metric(d,k) is not None] for k in ('loaded_per_1000_4w','delay_burden_4w')}
        p={'railroad':c,**current,'speed_4w':avg(window(latest),'speed'),'holds_4w':avg(window(latest),'holds'),'empty_4w':avg(window(latest),'empty'),'prior_date':d0.isoformat(),'volume_yoy':pct(current['units_handled_4w'],metric(d0,'units_handled_4w')),'burden_yoy':pct(current['delay_burden_4w'],metric(d0,'delay_burden_4w')),'burden_prev4':pct(current['delay_burden_4w'],metric(latest-timedelta(weeks=4),'delay_burden_4w')),'quality':'Reported scope unverified' if c in ('CN','CPKC') else 'As reported'}
        if affected(c,latest): p['quality']='Incomplete CSX report in window'
        if current['delay_burden_4w'] is None: p['quality']='Missing or quarantined volume/window'
        for name,k in [('equipment','loaded_per_1000_4w'),('burden','delay_burden_4w')]:
            pairs=hist[k]; alt=[v for d,v in pairs if d.year not in (2020,2021)]; cur=current[k]
            p[name+'_prior_n']=len(pairs); p[name+'_median']=median([v for d,v in pairs]) if pairs else None; p[name+'_median_alt']=median(alt) if len(alt)>=3 else None
            p[name+'_vs_median_alt']=pct(cur,p[name+'_median_alt']); p[name+'_rank']=1+sum(v>cur for d,v in pairs) if cur is not None and pairs else None
            p[name+'_last_higher']=max((d.year for d,v in pairs if cur is not None and v>cur),default=None)
        for d in past+[latest]:
            out['historical'].append({'railroad':c,'report_date':d.isoformat(),'year':d.year,'equipment':metric(d,'loaded_per_1000_4w'),'burden':metric(d,'delay_burden_4w'),'volume':metric(d,'units_handled_4w'),'daily_loaded':metric(d,'loaded_4w'),'quality':'Incomplete report' if affected(c,d) else 'As reported'})
        for i in range(12,-1,-1):
            d=latest-timedelta(weeks=i);out['trends'].append({'railroad':c,'report_date':d.isoformat(),'equipment':metric(d,'loaded_per_1000_4w'),'burden':metric(d,'delay_burden_4w'),'volume':metric(d,'units_handled_4w'),'speed':avg(window(d),'speed'),'quality':'Incomplete report' if affected(c,d) else 'As reported'})
        def lead(rule,evidence,question): out['leads'].append({'railroad':c,'rule':rule,'evidence':evidence,'reporting_question':question,'scope_note':p['quality']})
        if current['delay_burden_4w'] is None or affected(c,latest): lead('Data quality','Current burden incomplete or flagged.','Check original reporting and revisions before interpreting service.')
        elif c=='CPKC': lead('Limited history',f"Only {p['burden_prior_n']} comparable prior seasonal windows.",'Confirm reporting scope and compare only with combined-network history.')
        else:
            a=p['burden_vs_median_alt']; t=p['burden_prev4']; rank=p['burden_rank']; last=p['burden_last_higher']
            if a is not None and a>=.25: lead('Elevated seasonal burden',f'{a:+.1%} vs median excluding 2020–21.','Which operating constraints explain prolonged loaded-car inactivity?')
            if t is not None and abs(t)>=.20 and not affected(c,latest-timedelta(weeks=4)): lead('Four-week deterioration' if t>0 else 'Four-week improvement',f'{t:+.1%} vs preceding four weeks.','Is this sustained, and what do terminal and shipment-level measures show?')
            if rank is not None and p['burden_prior_n']>=3 and (last is None or latest.year-last>=3): lead('Unusual seasonal rank',f"Rank {rank} of {p['burden_prior_n']+1}; last higher: {last if last else 'none in available history'}.",'Verify historical comparison and ask carrier for context.')
        if c in ('CN','CPKC'): lead('Scope verification','Canadian reported geography not certified.','Confirm inventory, stationary-car and volume coverage before using ratios editorially.')
        if stats:
            tests=stats['railroads'][c]; base=tests['1'].get('result',{})
            for k in FIELDS:
                a,b=current[k],base.get(k)
                if (a is None)!=(b is None) or (a is not None and not math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-9)): raise ValueError(f'Statistics mismatch {c} {k}')
            if set(tests)!=set(map(str,range(1,29))): raise ValueError('Expected 28 test records')
            for i in range(1,29):
                t=tests[str(i)];out['research'].append({'railroad':c,'test':i,'method':t['name'],'status':t['status'],'release':'Research only' if i>3 else 'Descriptive; check scope','detail':t.get('reason') or json.dumps(t.get('result'),ensure_ascii=False,separators=(',',':')),'warnings':' | '.join(t.get('warnings',[]))})
        out['profiles'].append(p)
    return out

def export(report,folder):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
    for key in ('profiles','historical','trends','leads','research'):
        rows=report[key]
        if rows:
            with (folder/(key+'.csv')).open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    e=lambda s:html.escape(str(s)); fmt=lambda x,style='.2f': '—' if x is None else format(x,style)
    def table(headers,rows): return '<table><thead><tr>'+''.join('<th>'+e(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table>'
    body='<h1>Intermodal Network Intelligence</h1><p>Report date '+e(report['report_date'])+' · Four-week measures · Editorial research, not a service guarantee</p><h2>Network overview</h2>'
    body+=table(['Carrier','Idle index','Delay burden','Volume YoY','Burden YoY','Vs prior 4w','Vs alt median','Scope / quality'],[[p['railroad'],fmt(p['loaded_per_1000_4w']),fmt(p['delay_burden_4w']),fmt(p['volume_yoy'],'+.1%'),fmt(p['burden_yoy'],'+.1%'),fmt(p['burden_prev4'],'+.1%'),fmt(p['burden_vs_median_alt'],'+.1%'),p['quality']] for p in report['profiles']])
    body+='<h2>Reporting leads — verify before publication</h2>'+table(['Carrier','Signal','Evidence','Question','Scope'],[[r[k] for k in ('railroad','rule','evidence','reporting_question','scope_note')] for r in report['leads']])
    for p in report['profiles']:
        c=p['railroad']; body+='<h2>'+e(c)+' | historical comparison</h2>'+table(['Report','Idle index','Delay burden','Units handled','Quality'],[[r['report_date'],fmt(r['equipment']),fmt(r['burden']),fmt(r['volume'],',.0f'),r['quality']] for r in report['historical'] if r['railroad']==c])
    body+='<h2>Methodology</h2>'+table(['Topic','Definition'],report['notes'])+'<p>Research test details are in research.csv and report.json; no automated forecast or alarm release.</p>'
    (folder/'weekly_report.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>INI weekly report</title><style>body{font:15px system-ui;max-width:1200px;margin:32px auto;padding:0 20px;color:#142b3c}h1{color:#123b59}h2{margin-top:30px}table{border-collapse:collapse;width:100%;font-size:14px}th{background:#153d56;color:white;text-align:left}td,th{padding:9px;border-bottom:1px solid #d9e3e8;vertical-align:top}tr:nth-child(even){background:#f0f5f8}</style>'+body+'</html>',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('history',type=Path);p.add_argument('--stats',type=Path);p.add_argument('--out',type=Path,default=Path('ini_report'));a=p.parse_args();r=build(a.history,a.stats);export(r,a.out);print(r['report_date'],len(r['profiles']),'profiles',len(r['leads']),'leads',len(r['research']),'research records')
if __name__=='__main__':main()
