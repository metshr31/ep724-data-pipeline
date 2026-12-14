#!/usr/bin/env python3
"""Alternative alarm rules, retrospective sensitivity only, no notifications."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')

def evaluate(f,carrier,frozen,include_2022):
    f=f.set_index('report_date').sort_index(); f=f.reindex(pd.date_range(f.index.min(),f.index.max(),freq='W-WED')); d=f.index
    if carrier=='CSX' and pd.Timestamp('2026-11-04') in d: f.loc['2026-11-04',:]=np.nan
    r=f.loaded_per_1000.to_numpy(float); years=d.year.to_numpy(); days=d.dayofyear.to_numpy(); n=len(d); z=np.full(n,np.nan); q=z.copy(); med=z.copy()
    for year in sorted(set(years)):
        cutoff=min(year,2025) if frozen else year
        prev=[y for y in sorted(set(years)) if y<cutoff and y not in (2020,2021) and sum((years==y)&np.isfinite(r))>=40][-2:]
        if len(prev)<2: continue
        ref=np.isin(years,prev)&np.isfinite(r); center=np.full(n,np.nan); upper=center.copy()
        for i,day in enumerate(days):
            dist=abs(days-day); a=r[ref&(np.minimum(dist,365.25-dist)<=28)]
            if len(a)>=8: center[i]=np.median(a); upper[i]=np.quantile(a,.75)
        resid=r-center; a=resid[ref&np.isfinite(resid)]; scale=1.4826*np.median(abs(a-np.median(a)))
        if scale>0:
            m=years==year; z[m]=resid[m]/scale; q[m]=upper[m]; med[m]=center[m]
    cal=(years>=(2022 if include_2022 else 2023))&(years<=2024)&np.isfinite(z); ev=(years>=2025)&(years<=2026)&np.isfinite(z)
    if sum(cal)<(140 if include_2022 else 90): return {}
    def monitor(method,t):
        active=False; score=0.; low=0; history=[]; starts=[]; flags=np.zeros(n,bool); gaps=[]
        for i,a in enumerate(z):
            if not np.isfinite(a):
                if active: gaps.append(i)
                active=False; score=0.; low=0; history=[]; continue
            score=max(0,score+a-.25) if method=='CUSUM' else .3*a+.7*score
            elevated=r[i]>q[i]; history=(history+[elevated])[-3:]; low=low+1 if not elevated else 0
            if active and low>=2: active=False; score=0.; history=[]
            if not active and score>=t and sum(history)>=2: active=True; starts.append(i)
            flags[i]=active
        return flags,np.array(starts,dtype=int),gaps
    out={}
    for method in ('CUSUM','EWMA'):
        budget=6 if include_2022 else 4
        for t in (np.arange(.5,200.01,.25) if method=='CUSUM' else np.arange(.25,20.01,.05)):
            flags,starts,gaps=monitor(method,t)
            if sum(cal[starts])<=budget and np.mean(flags[cal])<=.20: break
        else: out[method]={'status':'no qualifying threshold'}; continue
        def describe(t):
            flags,starts,gaps=monitor(method,t); high=ev&(r>q); normal=ev&(r<=med)
            return {'threshold':float(t),'cal_starts':int(sum(cal[starts])),'cal_active':float(np.mean(flags[cal])),'eval_starts':[str(d[i].date()) for i in starts if ev[i]],'eval_active':float(np.mean(flags[ev])),'high_week_coverage':float(np.mean(flags[high])) if high.any() else None,'normal_week_active':float(np.mean(flags[normal])) if normal.any() else None,'latest_active':bool(flags[-1]),'latest_episode':str(d[starts[-1]].date()) if flags[-1] and len(starts) else None,'interrupted_by_missing':[str(d[i].date()) for i in gaps if years[i]>=2025]}
        out[method]={k:describe(t*x) for k,x in [('standard',1),('sensitive',.8),('conservative',1.2)]}
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('history',type=Path); p.add_argument('--output',type=Path,default=Path('alarm_sensitivity.json')); a=p.parse_args(); data=pd.read_csv(a.history,parse_dates=['report_date']); out={}
    for c in CARRIERS:
        out[c]={}
        for frozen in (True,False):
            for include in (True,False):
                k=('frozen' if frozen else 'adaptive')+('_2022_24' if include else '_2023_24');out[c][k]=evaluate(data[data.railroad==c],c,frozen,include)
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
if __name__=='__main__': main()
