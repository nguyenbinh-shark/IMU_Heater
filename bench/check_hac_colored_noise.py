"""Offline sensitivity of a parameter-only HAC candidate to correlated noise.

This is an exploratory check of the tuning method, not hardware validation or
an independent calibration of the physical sensor's noise.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'bench'),str(ROOT/'sim')]
from tune_hac_robust import build,case,run,load_plant,METRICS


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidate',type=Path,required=True)
    ap.add_argument('--plant',type=Path,default=ROOT/'data/identified/20261022_231653/identified_params.json')
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    lib=build(args.out);p,_=load_plant(args.plant)
    frozen=json.loads((ROOT/'sim/results/pure_pi4h_fc/tuned_params.json').read_text())
    candidate=json.loads(args.candidate.read_text())['controllers']['HACpurePI4H']['params']
    candidate=[float(f'{v:.6f}') for v in candidate]
    rows=[]
    for noise in [.03,.06,.10]:
        for rho in [0.,.15,.6,.9]:
            for seed in range(8):
                c=case(p,39000+seed,noise,ambient=26.,voltage=24.,cold=False,
                       phase=[0.,.3,.7][seed%3],uncertainty=.2)
                fresh=c['fresh'].astype(bool);count=int(fresh.sum())
                rng=np.random.default_rng(49000+seed)
                eps=rng.normal(0,noise,count)
                for k in range(1,count):eps[k]=rho*eps[k-1]+np.sqrt(1-rho*rho)*eps[k]
                c['noise'][fresh]=eps
                # Slow room-temperature movement is an additional exploratory stressor.
                c['env'][:,0]+=.25*np.sin(2*np.pi*np.arange(len(fresh))*.32/180.)
                for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure','HAC_candidate']:
                    kind='HACpurePI4H' if name=='HAC_candidate' else name
                    vector=candidate if name=='HAC_candidate' else frozen['controllers'][name]['params']
                    value,_=run(lib,c,kind,[float(f'{v:.6f}') for v in vector])
                    rows.append(dict(id=name,sigma_K=noise,rho=rho,seed=seed,**dict(zip(METRICS,value))))
    df=pd.DataFrame(rows);df.to_csv(args.out/'cases.csv',index=False)
    grouped=df.groupby(['sigma_K','rho','id'])[METRICS].mean()
    grouped.to_csv(args.out/'summary.csv')
    doc={'scope':'exploratory offline colored-noise sensitivity; not physical validation',
         'candidate':str(args.candidate),'plant':str(args.plant),'cases_per_controller':len(df)//5,
         'parameters_rounded_to_wire':candidate,'room_sine_amplitude_K':.25,'room_sine_period_s':180.,
         'physical_parameter_uncertainty_fraction':.2,'physical_noise_source_identified':False}
    (args.out/'provenance.json').write_text(json.dumps(doc,indent=2))
    print(grouped[['ss_rms_K','u_tv_per_min','ready_s']].round(5).to_string())


if __name__=='__main__':main()
