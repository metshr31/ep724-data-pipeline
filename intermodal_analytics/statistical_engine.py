#!/usr/bin/env python3
"""Independent INI research engine. Input: Phase 1 intermodal_history.csv."""
import argparse, json, warnings
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import statsmodels.api as sm
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge, LinearRegression, LogisticRegression, BayesianRidge
from sklearn.ensemble import RandomForestRegressor, IsolationForest, HistGradientBoostingRegressor
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import mean_absolute_error, silhouette_score, brier_score_loss, roc_auc_score

CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')
NAMES=('normalized metrics','historical benchmarks','z scores','correlation','conditional regression','change point','CUSUM','HAC significance','tipping point','lagged regression','random forest','time series','k-means','elasticity','quantile regression','predictive lag tests','isolation forest','PCA','Markov regimes','survival','recovery half-life','cumulative excess','event study','EWMA','risk classification','gradient boosting','Bayesian regression','block bootstrap')
class Skip(Exception): pass

def require(ok,msg):
    if not ok: raise Skip(msg)
def lag(a,k): return pd.Series(a).shift(k).to_numpy()
def roll(a): return pd.Series(a).rolling(4,min_periods=4).mean().to_numpy()
def div(a,b): return np.divide(a,b,out=np.full(len(b),np.nan),where=np.isfinite(b)&(b>0))
def mad(a): return 1.4826*np.median(abs(a-np.median(a)))
def pipe(m): return make_pipeline(StandardScaler(),m)
def mae(y,p): return mean_absolute_error(y,p)
def clean(x):
    if isinstance(x,dict): return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple,np.ndarray)): return [clean(v) for v in x]
    if isinstance(x,np.integer): return int(x)
    if isinstance(x,np.bool_): return bool(x)
    if isinstance(x,(float,np.floating)): return float(x) if np.isfinite(x) else None
    return x

def analyze(f,event=None):
    f=f.sort_values('report_date').set_index('report_date'); assert not f.index.has_duplicates and (f.index.dayofweek==2).all()
    f=f.reindex(pd.date_range(f.index.min(),f.index.max(),freq='W-WED')); dates=f.index; year=dates.year.to_numpy(); end=year[-1]; train=(year>=2018)&(year<end); test=year==end; n=len(f); day=dates.dayofyear.to_numpy(); s=np.sin(2*np.pi*day/365.25); c=np.cos(2*np.pi*day/365.25)
    r,b,v,l,cars,speed,h,empty=[f[k].to_numpy(float) for k in ('loaded_per_1000','delay_burden','units_handled','loaded','cars','speed','holds','empty')]; er=1000*div(empty,cars); th=div(v,cars); rr=1000*div(roll(l),roll(cars)); rb=7000*div(roll(l),roll(v)); stamp=lambda i:dates[i].date().isoformat()
    def season(a,q=.5,mask=train,width=14):
        out=[]
        for d in day:
            dist=abs(day-d); ref=a[mask&(np.minimum(dist,365.25-dist)<=width)&np.isfinite(a)]; out.append(np.quantile(ref,q) if len(ref)>=8 else np.nan)
        return np.array(out)
    base=season(r); an=r-base; severe=season(r,.9)
    def mask(X,y,min_n=104):
        good=np.isfinite(X).all(axis=1)&np.isfinite(y); m=train&good; require(m.sum()>=min_n,f'Need {min_n} complete training weeks; have {m.sum()}'); return m,test&good
    K=np.column_stack([speed,r,er,np.log1p(h),th]); kt=train&np.isfinite(K).all(axis=1)
    F=np.column_stack([r,lag(r,1),lag(r,3),lag(r,12),lag(r,51),speed,np.log1p(h),th,er,s,c,lag(np.log1p(h),3)])
    Y=lag(r,-1); ty=lag(year,-1); ok=np.isfinite(F).all(axis=1)&np.isfinite(Y); fit=ok&(ty<end)&(year>=2018); ev=ok&(ty==end)
    def forecast(m):
        require(fit.sum()>=104 and ev.sum()>=10 and np.isfinite(F[-1]).all(),'Insufficient lagged data'); m.fit(F[fit],Y[fit]); y=Y[ev]; return {'mae':mae(y,np.maximum(0,m.predict(F[ev]))),'persistence_mae':mae(y,r[ev]),'moving_average_mae':mae(y,roll(r)[ev]),'next':max(0,float(m.predict(F[-1:])[0])),'n_train':fit.sum(),'n_eval':ev.sum()}
    def historical(a):
        ix=[]
        for y in sorted(set(year[year<end])):
            target=dates[-1]-pd.DateOffset(years=int(end-y)); i=int(np.argmin(abs(dates-target)))
            if abs((dates[i]-target).days)<=3 and np.isfinite(a[i]): ix.append(i)
        return np.array(ix,dtype=int)
    def scaled():
        require(kt.sum()>=104 and np.isfinite(K[-1]).all(),'Insufficient multivariate data'); sc=StandardScaler().fit(K[kt]); return sc,sc.transform(K[kt])
    def paired():
        a=(r-lag(r,52))[-13:]; require(np.isfinite(a).all(),'Need 13 complete year-over-year pairs'); return a
    def event_index():
        require(event is not None,'No event configured'); i=int(dates.searchsorted(pd.Timestamp(event))); require(4<=i<n,'Event outside history'); return i
    def alarms(method):
        z=np.full(n,np.nan)
        for y in sorted(set(year)):
            eligible=[j for j in sorted(set(year)) if j<y and j not in (2020,2021) and sum((year==j)&np.isfinite(r))>=40][-2:]
            if len(eligible)<2: continue
            m=np.isin(year,eligible); residual=r-season(r,mask=m,width=28); scale=mad(residual[m&np.isfinite(residual)])
            if scale>0: z[year==y]=residual[year==y]/scale
        cal=train&(year>=end-3)&np.isfinite(z); require(cal.sum()>=104 and np.isfinite(z[-1]),'Need 104 walk-forward calibration weeks and current reference')
        def monitor(t):
            score=0.; active=False; starts=[]; flags=np.zeros(n,bool); scores=np.full(n,np.nan); low=0
            for i,a in enumerate(z):
                if not np.isfinite(a): score=0.; active=False; low=0; continue
                score=max(0,score+a-.25) if method=='CUSUM' else .3*a+.7*score; scores[i]=score
                if method=='CUSUM':
                    low=low+1 if a<=0 else 0
                    if active and low>=2: active=False; score=0.
                elif active and score<t/2: active=False
                if score>=t:
                    if not active: starts.append(i); active=True
                    if method=='CUSUM': score=0.
                flags[i]=active
            return scores,flags,np.array(starts,dtype=int)
        budget=2*len(set(year[cal])); grid=np.arange(.5,150.01,.25) if method=='CUSUM' else np.arange(.25,12.01,.05)
        for t in grid:
            scores,flags,starts=monitor(t)
            if sum(cal[starts])<=budget and (method=='CUSUM' or sum(flags&cal)<=.15*sum(cal)): break
        else: raise Skip('No threshold meets alarm budget')
        return {'threshold':t,'historical_starts':sum(cal[starts]),'calibration_weeks':sum(cal),'active_fraction':sum(flags&cal)/sum(cal),'current_year_starts':[stamp(i) for i in starts if test[i]],'score':scores[-1],'active':flags[-1],'episode_start':stamp(starts[-1]) if flags[-1] and len(starts) else None}
    def run(i):
        if i==1:
            return {k:f[k].iloc[-1] for k in ('cars_4w','loaded_4w','units_handled_4w','loaded_per_1000_4w','delay_burden_4w','excess_idle_cars_4w')}
        if i in (2,3):
            out={}
            for name,a in [('equipment',rr),('burden',rb)]:
                ix=historical(a); ref=a[ix]; require(len(ref)>=(5 if i==3 else 1) and np.isfinite(a[-1]),'Insufficient comparable complete windows'); alt=ref[~np.isin(year[ix],[2020,2021])]
                out[name]=({'z':(a[-1]-ref.mean())/ref.std(ddof=1) if ref.std(ddof=1)>0 else None,'robust_z':(a[-1]-np.median(ref))/mad(ref) if mad(ref)>0 else None} if i==3 else {'current':a[-1],'history':{stamp(j):a[j] for j in ix},'median':np.median(ref),'median_excluding_2020_21':np.median(alt) if len(alt) else None,'worst_rank':1+sum(ref>a[-1]),'n':len(ref)+1,'all_season_percentile':100*np.mean(a[train&np.isfinite(a)]<=a[-1])})
            return out
        if i==4:
            out={}
            for name,a in [('speed',speed),('holds',h),('volume',v),('throughput',th),('empty_ratio',er)]:
                m=train&np.isfinite(a)&np.isfinite(r); require(m.sum()>=52,'Need 52 paired weeks'); out[name]={'rho':spearmanr(a[m],r[m]).statistic,'n':sum(m)}
            return out
        if i==5:
            X=np.column_stack([speed,th,np.log1p(h),s,c]); m,e=mask(X,r); require(e.sum()>=10 and np.isfinite(X[-4:]).all(),'Incomplete evaluation'); model=pipe(Ridge(alpha=10)).fit(X[m],np.log1p(r[m])); pred=lambda x:np.maximum(0,np.expm1(model.predict(x))); expected=np.average(pred(X[-4:]),weights=cars[-4:]); return {'expected_4w':expected,'actual_4w':rr[-1],'residual':rr[-1]-expected,'train_log_r2':model.score(X[m],np.log1p(r[m])),'evaluation_mae':mae(r[e],pred(X[e]))}
        if i==6:
            ix=np.flatnonzero(test); a=an[ix]; require(len(a)>=13 and np.isfinite(a).all(),'Incomplete season-adjusted current year'); ss=np.sum((a-a.mean())**2); require(ss>0,'Constant series'); v0,k=min((np.sum((a[:j]-a[:j].mean())**2)+np.sum((a[j:]-a[j:].mean())**2),j) for j in range(6,len(a)-5)); return {'candidate':stamp(ix[k]),'before':a[:k].mean(),'after':a[k:].mean(),'bic_gain':len(a)*np.log(ss/max(v0,1e-12))-2*np.log(len(a))}
        if i==7: return alarms('CUSUM')
        if i==8:
            a=paired(); m=sm.OLS(a,np.ones((len(a),1))).fit(cov_type='HAC',cov_kwds={'maxlags':2},use_t=True); return {'difference':m.params[0],'ci95':m.conf_int()[0],'p':m.pvalues[0]}
        if i==9:
            X=np.column_stack([v/1000,s,c]); m,e=mask(X,r); require(e.sum()>=10,'Need evaluation data'); lin=LinearRegression().fit(X[m],r[m]); best=None
            for k in np.unique(np.quantile(X[m,0],np.arange(.15,.86,.05))):
                Z=np.column_stack([X,np.maximum(0,X[:,0]-k)]); mod=LinearRegression().fit(Z[m],r[m]); err=np.mean((r[m]-mod.predict(Z[m]))**2)
                if best is None or err<best[0]: best=err,k,mod,Z
            _,k,mod,Z=best; return {'candidate_units':1000*k,'slope_below':mod.coef_[0],'slope_above':mod.coef_[0]+mod.coef_[-1],'linear_mae':mae(r[e],lin.predict(X[e])),'hinge_mae':mae(r[e],mod.predict(Z[e]))}
        if i==10: return forecast(pipe(Ridge(alpha=10)))
        if i==11: return forecast(RandomForestRegressor(n_estimators=300,min_samples_leaf=5,random_state=42,n_jobs=1))
        if i==12:
            ix=np.flatnonzero(test); tr=np.flatnonzero(train&np.isfinite(r)); require(len(tr)>=104 and len(ix)>=10,'Insufficient history'); ex=np.column_stack([s,c]); m=SARIMAX(r[tr[0]:ix[0]],exog=ex[tr[0]:ix[0]],order=(1,0,0),trend='c').fit(disp=False); p=[]
            for j in ix: p.append(float(m.forecast(1,exog=ex[j:j+1])[0])); m=m.append(r[j:j+1],exog=ex[j:j+1],refit=False)
            a=r[ix]; prev=lag(r,1)[ix]; avg=lag(roll(r),1)[ix]; good=np.isfinite(a+prev+avg+np.array(p)); require(good.sum()>=10,'Insufficient evaluation'); d=(dates[-1]+pd.Timedelta(weeks=1)).dayofyear; return {'mae':mae(a[good],np.maximum(0,np.array(p)[good])),'persistence_mae':mae(a[good],prev[good]),'moving_average_mae':mae(a[good],avg[good]),'next':max(0,float(m.forecast(1,exog=[[np.sin(2*np.pi*d/365.25),np.cos(2*np.pi*d/365.25)]])[0])),'n_eval':sum(good)}
        if i==13:
            sc,z=scaled(); out={}
            for k in range(2,6):
                m=KMeans(n_clusters=k,n_init=20,random_state=42).fit(z); out[k]={'silhouette':silhouette_score(z,m.labels_),'centers':m.cluster_centers_,'latest':m.predict(sc.transform(K[-1:]))[0]}
            return out
        if i==14:
            X=sm.add_constant(np.column_stack([np.log(v),np.log(cars),s,c,np.arange(n)/52])); y=np.log1p(l); m,_=mask(X,y); fit0=sm.OLS(y[m],X[m]).fit(cov_type='HAC',cov_kwds={'maxlags':4}); return {'coefficient_log_loaded_plus_one':fit0.params[1],'ci95':fit0.conf_int()[1],'p':fit0.pvalues[1]}
        if i==15:
            X=sm.add_constant(np.column_stack([v/10000,cars/1000,s,c,np.arange(n)/52])); m,_=mask(X,r); return {q:sm.QuantReg(r[m],X[m]).fit(q=q,max_iter=5000).params[1] for q in (.5,.9)}
        if i==16:
            out={}
            for name,a in [('holds',np.log1p(h)),('volume',np.log(v)),('speed',speed),('empty_ratio',er)]:
                a=a-season(a); X=sm.add_constant(np.column_stack([lag(an,1),lag(an,2),lag(a,1),lag(a,2)])); m,_=mask(X,an); mod=sm.OLS(an[m],X[m]).fit(cov_type='HAC',cov_kwds={'maxlags':4}); p=float(mod.wald_test(np.eye(5)[3:],scalar=True).pvalue); out[name]={'p':p,'bonferroni_p':min(1,4*p)}
            return out
        if i==17:
            sc,z=scaled(); m=IsolationForest(n_estimators=300,random_state=42,n_jobs=1).fit(z); ref=-m.score_samples(z); ix=np.flatnonzero(test&np.isfinite(K).all(axis=1)); p=-m.score_samples(sc.transform(K[ix])); cut=np.quantile(ref,.95); return {'flags':[stamp(j) for j,a in zip(ix,p) if a>cut],'latest_percentile':100*np.mean(ref<=p[-1])}
        if i==18:
            _,z=scaled(); m=PCA().fit(z); return {'feature_order':['speed','loaded_ratio','empty_ratio','log_holds','throughput'],'variance':m.explained_variance_ratio_,'loadings':m.components_}
        if i==19:
            stop=np.flatnonzero(test)[0]; start=max(0,max(np.flatnonzero(~np.isfinite(an[:stop])),default=-1)+1); require(stop-start>=104 and np.isfinite(an[start:]).all(),'Need continuous history'); np.random.seed(42); m=MarkovRegression(an[start:stop],k_regimes=2,trend='c',switching_variance=True).fit(disp=False,search_reps=8,maxiter=300); require(m.mle_retvals['converged'],'Markov fit did not converge'); state=int(np.argmax(m.params[2:4])); p=MarkovRegression(an[start:],k_regimes=2,trend='c',switching_variance=True).filter(m.params).filtered_marginal_probabilities[:,state]; return {'latest_higher_state_probability':p[-1],'state_means':m.params[2:4],'expected_duration':1/(1-m.regime_transition[state,state,0])}
        if i==20:
            t=season(r,.75); valid=np.isfinite(r+t); high=valid&(r>t); ep=[]; start=None
            for j in range(n+1):
                ok=j<n and train[j] and valid[j]; hh=ok and high[j]
                if hh and start is None: start=j
                if not hh and start is not None:
                    if start>0 and train[start-1] and valid[start-1]: ep.append((j-start,int(ok)))
                    start=None
            require(len(ep)>=5,'Need five historical episodes'); surv=1.; med=None; s4=1.
            for d in sorted(set(a for a,b0 in ep)):
                surv*=1-sum(a==d and b0 for a,b0 in ep)/sum(a>=d for a,b0 in ep)
                if med is None and surv<=.5: med=d
                if d<=4: s4=surv
            cur=0
            for a in high[::-1]:
                if not a: break
                cur+=1
            return {'episodes':len(ep),'median_weeks':med,'survival_after_4w':s4,'current_weeks':cur,'right_censored':sum(not b0 for a,b0 in ep)}
        if i==21:
            j=event_index(); require(np.isfinite(rr[j-1:]).all(),'Incomplete event window'); p=j+int(np.argmax(rr[j:])); base0=rr[j-1]; require(rr[p]>base0,'No elevated post-event peak'); hit=next((k for k in range(p+1,n) if rr[k]<=(rr[p]+base0)/2),None); return {'baseline':base0,'peak_date':stamp(p),'peak':rr[p],'weeks_to_half_recovery':hit-p if hit is not None else None,'right_censored':hit is None}
        if i==22:
            excess=7*l-season(b)*v/1000; m=test&np.isfinite(excess); require(m.sum()>=10,'Insufficient seasonal benchmark'); return {'net_railcar_days':sum(excess[m]),'positive_railcar_days':sum(np.maximum(0,excess[m])),'covered_weeks':sum(m),'current_year_weeks':sum(test)}
        if i==23:
            j=event_index(); return {stamp(k):{'ratio_4w':rr[k],'burden_4w':rb[k],'volume_4w':roll(v)[k],'speed_4w':roll(speed)[k],'holds_4w':roll(h)[k]} for k in range(j-1,n)}
        if i==24: return alarms('EWMA')
        if i==25:
            a=lag(r,-1); b0=lag(r,-2); t1=lag(severe,-1); t2=lag(severe,-2); y=np.where(np.isfinite(a+b0+t1+t2),((a>t1)|(b0>t2)).astype(float),np.nan); yy=lag(year,-2); g=np.isfinite(F).all(axis=1)&np.isfinite(y); tr=g&(yy<end)&(year>=2018); te=g&(yy==end)&test; require(tr.sum()>=104 and te.sum()>=10 and len(np.unique(y[tr]))==2 and np.isfinite(F[-1]).all(),'Insufficient classification history'); m=pipe(LogisticRegression(C=.1,max_iter=1000)).fit(F[tr],y[tr]); p=m.predict_proba(F[te])[:,1]; return {'brier':brier_score_loss(y[te],p),'baseline_brier':brier_score_loss(y[te],np.full(len(p),y[tr].mean())),'auc':roc_auc_score(y[te],p) if len(np.unique(y[te]))==2 else None,'events':sum(y[te]),'n_eval':sum(te),'next_probability':m.predict_proba(F[-1:])[0,1]}
        if i==26:
            out={'hist_gradient':forecast(HistGradientBoostingRegressor(max_iter=150,max_leaf_nodes=7,min_samples_leaf=15,l2_regularization=2,random_state=42))}
            try:
                from xgboost import XGBRegressor
                out['xgboost']=forecast(XGBRegressor(n_estimators=150,max_depth=2,learning_rate=.04,n_jobs=1,random_state=42,verbosity=0))
            except ImportError: out['xgboost']='optional dependency absent'
            return out
        if i==27:
            require(fit.sum()>=104 and ev.sum()>=10 and np.isfinite(F[-1]).all(),'Insufficient lagged data'); sc=StandardScaler().fit(F[fit]); m=BayesianRidge().fit(sc.transform(F[fit]),np.log1p(Y[fit])); mu,sd=m.predict(sc.transform(F[ev]),return_std=True); nm,ns=m.predict(sc.transform(F[-1:]),return_std=True); return {'median_mae':mae(Y[ev],np.maximum(0,np.expm1(mu))),'coverage_90':np.mean(abs(np.log1p(Y[ev])-mu)<=1.645*sd),'next_median':max(0,np.expm1(nm[0])),'interval_90':np.maximum(0,np.expm1(nm[0]+np.array([-1,1])*1.645*ns[0])),'n_eval':sum(ev)}
        if i==28:
            a=paired(); rng=np.random.default_rng(42); out={}; N=len(a)
            for size in (3,4,6):
                ix=(rng.integers(0,N,size=(20000,int(np.ceil(N/size))))[:,:,None]+np.arange(size))%N; out[size]=np.quantile(a[ix.reshape(20000,-1)[:,:N]].mean(axis=1),[.025,.975])
            return {'difference':a.mean(),'ci95_by_block':out}
    results={}
    for i,name in enumerate(NAMES,1):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter('always')
            try: item={'status':'ok','result':run(i)}
            except Skip as e: item={'status':'insufficient','reason':str(e)}
            except Exception as e: item={'status':'error','reason':f'{type(e).__name__}: {e}'}
            if w: item['warnings']=list(dict.fromkeys(str(x.message) for x in w))[:8]
        results[str(i)]={'name':name,**item}
    return clean(results)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('history',type=Path); p.add_argument('--output',type=Path,default=Path('ini_statistics.json')); p.add_argument('--event',action='append',default=[]); p.add_argument('--carriers',nargs='+',choices=CARRIERS,default=list(CARRIERS)); a=p.parse_args()
    events=dict(x.split('=',1) for x in a.event); f=pd.read_csv(a.history,parse_dates=['report_date']); out={'schema_version':1,'research_only':True,'latest_report':str(f.report_date.max().date()),'evaluation':'Latest calendar year held out from model fitting; model selection and thresholds exploratory','scope':'Intermodal only; CN/CPKC geographic comparability uncertified; no merger splicing','railroads':{}}
    for carrier in a.carriers:
        result=analyze(f[f.railroad==carrier],events.get(carrier)); out['railroads'][carrier]=result; print(carrier,{s:sum(t['status']==s for t in result.values()) for s in ('ok','insufficient','error')},flush=True)
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n'); return int(any(t['status']=='error' for rr0 in out['railroads'].values() for t in rr0.values()))
if __name__=='__main__': raise SystemExit(main())
