"""Refine nine original HAC SQM parameters on multiple exploratory plants.

Minimize measured RMS with a worst-case overshoot penalty, retaining cold starts.
Neither plant is declared physically validated; fresh hardware remains decisive.
"""
import argparse
from dataclasses import replace
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'bench'),str(ROOT/'sim')]
from tune_hac_robust import build,case,colored_noise,load_plant,run,METRICS
from controllers import HACPurePI4H
from hac_parameter_campaign import digest,FROZEN,ELF


def make_cases(models, holdout=False):
    result=[]
    for model,p in enumerate(models):
        for i in range(48 if holdout else 12):
            seed=(201000 if holdout else 171000)+100*model+i
            c=case(replace(p,sensor_delay=[0,p.sensor_delay,.6][i%3]),seed,
                [0,.03,.06,.10][i%4],ambient=[25,26,28][i%3],voltage=[23.6,24,24.2][i%3],
                cold=(i>=32 if holdout else i>=6),uncertainty=.15,phase=[0,.1,.6][i%3])
            colored_noise(c,[0,.15,.6][(i//3)%3],seed+10000,.25)
            c.update(model=model,case=i)
            result.append(c)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--maxiter',type=int,default=250)
    ap.add_argument('--population',type=int,default=48)
    ap.add_argument('--seeds',type=int,nargs='+',default=[71,72,73])
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    paths=[ROOT/'data/identified/20261022_231653/identified_params.json',
           ROOT/'data/hac_anchored_identification_20261028_200944/identified_params.json']
    models=[load_plant(p)[0] for p in paths]
    original=json.loads(FROZEN.read_text())
    initial_path=ROOT/'data/hac_v4_rounded_20261029/candidate_wire_params.json'
    initial=json.loads(initial_path.read_text())['params']
    sources=paths+[FROZEN,ELF,Path(__file__),initial_path,ROOT/'firmware/App/controllers.c',
        ROOT/'firmware/App/controllers.h',ROOT/'bench/tune_hac_robust.py',ROOT/'bench/hac_tuning_kernel.c']
    manifest={str(p):digest(p) for p in sources}
    (args.out/'source_hashes.json').write_text(json.dumps(manifest,indent=2))
    lib=build(args.out)
    training=make_cases(models)
    groups=[np.array([i for i,c in enumerate(training) if c['model']==model and c['cold']==cold])
            for model in [0,1] for cold in [False,True]]
    baselines={}
    for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure']:
        vector=[float(f'{v:.6f}') for v in original['controllers'][name]['params']]
        baselines[name]=np.array([run(lib,c,name,vector)[0] for c in training])
    refs=np.array([np.minimum(baselines['PI'][g].mean(axis=0),baselines['FuzzypurePI4H'][g].mean(axis=0)) for g in groups])
    calls=0;best_seen=float('inf');started=time.time()
    def loss(vector):
        nonlocal calls,best_seen
        calls+=1
        values=np.array([run(lib,c,'HACpurePI4H',vector)[0] for c in training])
        mean=np.array([values[g].mean(axis=0) for g in groups])
        ratios=mean[:,0]/np.maximum(refs[:,0],.02)
        activity=mean[:,1]/np.maximum(refs[:,1],.02)
        cost=float(np.mean(ratios)+3*np.mean(np.maximum(ratios[[0,2]]-1,0)**2)
            +10*max(values[:,3].max()-.75,0)**2
            +.1*np.mean(activity)+.1*np.mean(np.maximum(values[:,2]-300,0)**2/300**2))
        best_seen=min(best_seen,cost)
        if calls%512==0:
            state={'status':'tuning','pid':os.getpid(),'evaluations':calls,'best_cost':best_seen,
                'elapsed_s':time.time()-started,'time':dt.datetime.now().astimezone().isoformat()}
            (args.out/'progress.json').write_text(json.dumps(state,indent=2))
            print(json.dumps(state),flush=True)
        return cost
    candidates=[]
    for seed in args.seeds:
        rng=np.random.default_rng(seed)
        population=rng.uniform(.02,.98,(args.population,9))
        population[0]=initial
        population[1]=original['controllers']['HACpurePI4H']['params']
        population[2:args.population//2]=np.clip(np.array(initial)+rng.normal(0,.08,(args.population//2-2,9)),.02,.98)
        fit=differential_evolution(loss,HACPurePI4H.bounds,init=population,seed=seed,
            maxiter=args.maxiter,tol=1e-7,polish=False)
        candidates.append({'seed':seed,'cost':float(fit.fun),'params':fit.x.tolist(),'nfev':fit.nfev})
        (args.out/'candidates.json').write_text(json.dumps(candidates,indent=2))
        print('SEED',json.dumps(candidates[-1]),flush=True)
    selected=min(candidates,key=lambda x:x['cost'])
    vector=[float(f'{v:.6f}') for v in selected['params']]
    payload={'controller':'HACpurePI4H','params':vector,'hardware_validated':False,
        'thermal_model_validated':False,'design':'Multi-model RMS refinement with worst-case cold/warm overshoot penalty',
        'selection':'Minimum training cost, frozen before fresh holdout; no selection from holdout',
        'training_cost':selected['cost'],'wire_training_cost':loss(vector),'source_sha256':manifest}
    (args.out/'candidate_wire_params.json').write_text(json.dumps(payload,indent=2)+'\n')
    rows=[]
    holdout=make_cases(models,True)
    for split,cases in [('training',training),('holdout',holdout)]:
        for c in cases:
            for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure','V4','candidate']:
                kind='HACpurePI4H' if name in ['V4','candidate'] else name
                params=vector if name=='candidate' else initial if name=='V4' else original['controllers'][name]['params']
                params=[float(f'{v:.6f}') for v in params]
                value,_=run(lib,c,kind,params)
                rows.append(dict(split=split,model=c['model'],cold=c['cold'],case=c['case'],id=name,
                    **dict(zip(METRICS,value))))
    frame=pd.DataFrame(rows);frame.to_csv(args.out/'simulation.csv',index=False)
    summary=frame.groupby(['split','model','cold','id'])[METRICS].mean()
    summary.to_csv(args.out/'summary.csv')
    (args.out/'state.json').write_text(json.dumps({'status':'offline_complete','pid':os.getpid(),
        'evaluations':calls,'hardware_validated':False,'time':dt.datetime.now().astimezone().isoformat()},indent=2))
    print(summary.to_string(),flush=True)


if __name__=='__main__':main()
