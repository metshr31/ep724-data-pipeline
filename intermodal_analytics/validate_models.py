#!/usr/bin/env python3
"""Independent INI retrospective validation; reads Phase 1 CSV only."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge,BayesianRidge,LogisticRegression
from sklearn.ensemble import RandomForestRegressor,HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score
from xgboost import XGBRegressor
from statsmodels.tsa.statespace.sarimax import SARIMAX
CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')
BASE=('persistence','mean4','seasonal52')
MODELS=('ridge','forest','gradient','xgboost','bayes_log','ar1_seasonal')
def lag(x,k): return pd.Series(x).shift(k).to_numpy()
def safe(x):
    if isinstance(x,dict): return {str(k):safe(v) for k,v in x.items()}
    if isinstance(x,(tuple,list,np.ndarray)): return [safe(v) for v in x]
    if isinstance(x,np.generic): return safe(x.item())
    return None if isinstance(x,float) and not np.isfinite(x) else x

def alarms(r,d):
    yr=d.year.to_numpy(); day=d.dayofyear.to_numpy(); n=len(r); z=np.full(n,np.nan); med=z.copy(); high=z.copy()
    for y in sorted(set(yr)):
        prev=[j for j in sorted(set(yr)) if j<y and j not in (2020,2021) and sum((yr==j)&np.isfinite(r))>=40][-2:]
        if len(prev)<2: continue
        m=np.isin(yr,prev)&np.isfinite(r); loc=z.copy()*np.nan; q=loc.copy()
        for i,dd in enumerate(day):
            dist=abs(day-dd); a=r[m&(np.minimum(dist,365.25-dist)<=28)]
            if len(a)>=8: loc[i]=np.median(a); q[i]=np.quantile(a,.75)
        res=r-loc; a=res[m&np.isfinite(res)]; scale=1.4826*np.median(abs(a-np.median(a)))
        if scale>0: z[yr==y]=res[yr==y]/scale; med[yr==y]=loc[yr==y]; high[yr==y]=q[yr==y]
    cal=(yr>=2023)&(yr<=2024)&np.isfinite(z); ev=(yr>=2025)&(yr<=2026)&np.isfinite(z)
    def monitor(method,t):
        active=False; score=0.; low=0; starts=[]; flags=np.zeros(n,bool)
        for i,a in enumerate(z):
            if not np.isfinite(a): active=False; score=0.; low=0; continue
            score=max(0,score+a-.25) if method=='CUSUM' else .3*a+.7*score
            low=low+1 if a<=0 else 0
            if active and low>=2 and (method=='CUSUM' or score<t/2): active=False; score=0.
            if not active and score>=t: active=True; starts.append(i)
            flags[i]=active
        return flags,np.asarray(starts,dtype=int)
    out={}
    if sum(cal)<90: return out
    for method in ('CUSUM','EWMA'):
        for t in (np.arange(.5,200.01,.25) if method=='CUSUM' else np.arange(.25,20.01,.05)):
            f,s=monitor(method,t)
            if sum(cal[s])<=4 and sum(f&cal)<=.20*sum(cal): break
        else: out[method]={'status':'no qualifying threshold'}; continue
        def stats(t):
            f,s=monitor(method,t); hi=ev&(r>high); lo=ev&(r<=med)
            return {'threshold':t,'cal_starts':sum(cal[s]),'cal_active':np.mean(f[cal]),'eval_starts':[str(d[i].date()) for i in s if ev[i]],'eval_active':np.mean(f[ev]),'high_week_coverage':np.mean(f[hi]) if hi.any() else None,'normal_week_active':np.mean(f[lo]) if lo.any() else None,'latest_active':f[-1],'latest_episode':str(d[s[-1]].date()) if f[-1] and len(s) else None}
        out[method]={k:stats(t*x) for k,x in [('standard',1),('sensitive',.8),('conservative',1.2)]}
    return out

def validate(f,carrier,exclude=True):
    f=f.set_index('report_date').sort_index(); assert not f.index.has_duplicates and (f.index.dayofweek==2).all()
    f=f.reindex(pd.date_range(f.index.min(),f.index.max(),freq='W-WED')); d=f.index; yr=d.year.to_numpy(); day=d.dayofyear.to_numpy()
    if carrier=='CSX' and exclude and pd.Timestamp('2026-11-04') in d: f.loc['2026-11-04',:]=np.nan
    r,v,c,h,s,e=[f[k].to_numpy(float) for k in ('loaded_per_1000','units_handled','cars','holds','speed','empty')]
    with np.errstate(divide='ignore',invalid='ignore'): th=v/c; er=1000*e/c
    ex=np.column_stack([np.sin(2*np.pi*day/365.25),np.cos(2*np.pi*day/365.25)])
    X=np.column_stack([lag(r,1),lag(r,2),lag(r,4),lag(r,13),lag(r,52),lag(s,1),lag(np.log1p(h),1),lag(th,1),lag(er,1),ex,lag(np.log1p(h),4)])
    p=pd.DataFrame({'date':d,'actual':r,'persistence':lag(r,1),'mean4':lag(pd.Series(r).rolling(4,min_periods=4).mean(),1),'seasonal52':lag(r,52)})
    for k in MODELS+('lo','hi','risk','event','risk_base'): p[k]=np.nan
    complete=np.isfinite(X).all(axis=1)&np.isfinite(r); folds=[]
    for y in range(2021,2027):
        past=(yr<y)&(yr>=2018); tr=past&complete; te=(yr==y)&complete
        if sum(tr)<104 or sum(te)<10: continue
        a,b=X[tr],r[tr]; t=X[te]; sc=StandardScaler().fit(a)
        models={'ridge':make_pipeline(StandardScaler(),Ridge(alpha=10)), 'forest':RandomForestRegressor(n_estimators=300,min_samples_leaf=5,random_state=42,n_jobs=1),'gradient':HistGradientBoostingRegressor(max_iter=150,max_leaf_nodes=7,min_samples_leaf=15,l2_regularization=2,random_state=42),'xgboost':XGBRegressor(n_estimators=150,max_depth=2,learning_rate=.04,n_jobs=1,random_state=42,verbosity=0)}
        for k,m in models.items(): m.fit(a,b); p.loc[te,k]=np.maximum(0,m.predict(t))
        m=BayesianRidge().fit(sc.transform(a),np.log1p(b)); mu,sd=m.predict(sc.transform(t),return_std=True)
        for k,z in [('bayes_log',mu),('lo',mu-1.645*sd),('hi',mu+1.645*sd)]: p.loc[te,k]=np.maximum(0,np.expm1(z))
        # Seasonal AR(1), estimated by conditional least squares; uses observed previous week.
        A=np.column_stack([np.ones(len(r)),lag(r,1),ex,lag(ex[:,0],1),lag(ex[:,1],1)]); good=np.isfinite(A).all(axis=1)&np.isfinite(r); fit=past&good; ix=(yr==y)&good
        coef=np.linalg.lstsq(A[fit],r[fit],rcond=None)[0]; p.loc[ix,'ar1_seasonal']=np.maximum(0,A[ix]@coef)
        # Severe event threshold defined at start of each fold using prior years only.
        q=np.full(len(r),np.nan)
        for i,dd in enumerate(day):
            dist=abs(day-dd); ref=r[past&(np.minimum(dist,365.25-dist)<=14)&np.isfinite(r)]
            if len(ref)>=8: q[i]=np.quantile(ref,.9)
        nxt=lag(r,-1); qnext=lag(q,-1); valid=np.isfinite(r+nxt+q+qnext)&np.isfinite(X).all(axis=1); event=((r>q)|(nxt>qnext)).astype(int)
        rt=valid&past&(lag(yr,-1)<y); re=valid&(yr==y)&(lag(yr,-1)==y)
        if sum(rt)>=104 and len(np.unique(event[rt]))==2 and sum(re):
            m=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1000)).fit(X[rt],event[rt]); p.loc[re,'risk']=m.predict_proba(X[re])[:,1]; p.loc[re,'event']=event[re]; p.loc[re,'risk_base']=event[rt].mean()
        folds.append({'year':y,'train':sum(tr),'candidate':sum(te)})
    common=p.dropna(subset=['actual',*BASE,*MODELS]); sel=common[common.date.dt.year.between(2021,2024)]; ev=common[common.date.dt.year.between(2025,2026)]
    def scores(a): return {k:np.mean(abs(a.actual-a[k])) for k in BASE+MODELS} if len(a) else {}
    ss,es=scores(sel),scores(ev); chosen=min(ss,key=ss.get) if ss else None; baseline=min(BASE,key=ss.get) if ss else None
    gain=1-es[chosen]/es[baseline] if chosen and es and es[baseline]>0 else None
    risk=p[p.date.dt.year.between(2025,2026)].dropna(subset=['risk','event','risk_base']); yy=risk.event
    naive=p[p.date.dt.year.between(2025,2026)].dropna(subset=['actual','persistence','mean4'])
    return {'folds':folds,'selection_n':len(sel),'eval_n':len(ev),'selection_mae':ss,'evaluation_mae':es,'yearly':{y:{'n':len(a),'mae':scores(a)} for y,a in common.groupby(common.date.dt.year)},'selected':chosen,'baseline':baseline,'gain':gain,'bayes_coverage':np.mean((ev.actual>=ev.lo)&(ev.actual<=ev.hi)) if len(ev) else None,'risk':{'n':len(risk),'events':sum(yy),'brier':np.mean((yy-risk.risk)**2) if len(risk) else None,'baseline_brier':np.mean((yy-risk.risk_base)**2) if len(risk) else None,'auc':roc_auc_score(yy,risk.risk) if yy.nunique()==2 else None},'naive':{'n':len(naive),'persistence':np.mean(abs(naive.actual-naive.persistence)),'mean4':np.mean(abs(naive.actual-naive.mean4))},'alarms':alarms(r,d)},p

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('history',type=Path); p.add_argument('--out',type=Path,default=Path('validation_output')); a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    data=pd.read_csv(a.history,parse_dates=['report_date']); results={'input_sha256':hashlib.sha256(a.history.read_bytes()).hexdigest(),'selection_years':[2021,2024],'evaluation_years':[2025,2026],'retrospective_only':True,'carriers':{}}
    for c in CARRIERS:
        f=data[data.railroad==c]; result,pred=validate(f,c); results['carriers'][c]=result; pred.to_csv(a.out/(c+'_forecasts.csv'),index=False); print(c,result['selected'],result['selection_n'],result['eval_n'],result['gain'],flush=True)
        if c=='CSX': results['csx_include_outage_sensitivity'],_=validate(f,c,exclude=False)
    (a.out/'validation_results.json').write_text(json.dumps(safe(results),indent=2,allow_nan=False)+'\n')
if __name__=='__main__': main()
