#!/usr/bin/env python3
"""Paired forecast error uncertainty from Phase 4 CSVs; 20,000 circular block resamples."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    a=p.parse_args(); root=a.directory
    report=json.loads((root/"validation_results.json").read_text())
    rng=np.random.default_rng(42); out={}
    for carrier,r in report["carriers"].items():
        if r["selected"] is None: continue
        f=pd.read_csv(root/(carrier+"_forecasts.csv"),parse_dates=["date"])
        f=f.dropna(subset=["actual","persistence","mean4","seasonal52","ridge","forest","gradient","xgboost","bayes_log","ar1_seasonal"])
        f=f[f.date.dt.year.between(2025,2026)]
        diff=(abs(f.actual-f[r["baseline"]])-abs(f.actual-f[r["selected"]])).to_numpy()
        groups=[]
        for _,g in f.groupby(f.date.dt.year):
            for _,run in g.groupby(g.date.diff().dt.days.ne(7).cumsum()):
                groups.append((abs(run.actual-run[r["baseline"]])-abs(run.actual-run[r["selected"]])).to_numpy())
        ci={}
        for b in (3,4,6):
            sims=np.zeros(20000)
            for g in groups:
                n=len(g)
                ix=(rng.integers(0,n,(20000,int(np.ceil(n/b))))[:,:,None]+np.arange(b))%n
                sims+=g[ix.reshape(20000,-1)[:,:n]].sum(1)
            ci[b]=np.quantile(sims/len(diff),[.025,.975]).tolist()
        out[carrier]={"error_reduction":float(diff.mean()),"ci":ci,"n":len(diff)}
    (root/"paired_error_bootstrap.json").write_text(json.dumps(out,indent=2)+"\n")
if __name__=="__main__": main()
