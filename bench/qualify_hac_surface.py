"""Offline qualification of a frozen surface-designed HAC candidate.

Thermal models are exploratory stress cases, explicitly not validated plants.
No hardware interface is imported or opened.
"""
import argparse
import ctypes
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'bench'),str(ROOT/'sim')]
from controllers import HACPurePI4H
from tune_hac_surface import evaluate
from tune_hac_robust import build,case,colored_noise,load_plant,run,METRICS
from hac_parameter_campaign import digest,FROZEN,ELF


def numeric_check(lib, vector):
    rng = np.random.default_rng(92471)
    values = np.round((40+np.cumsum(rng.normal(0,.06,1800)))/.125)*.125
    values[:250] = np.round(np.linspace(27,40,250)/.125)*.125
    values[700:750] = 35
    values[1200:1250] = 43
    arr = (ctypes.c_float*9)(*vector)
    state = ctypes.create_string_buffer(lib.hc_ctrl_size())
    if lib.ctrl_configure(state,10,arr,9):
        raise RuntimeError('native controller rejected parameters')
    lib.ctrl_reset(state,40)
    reference = HACPurePI4H(vector)
    reference.reset(40)
    errors = []
    for value in values:
        # Exercise held samples too; both controllers must preserve output.
        for fresh in [True,False,False,False]:
            native = lib.ctrl_update(state,float(value),int(fresh))
            python = reference.update(value,fresh)
            if not 0<=native<=1 or not np.isfinite(native):
                raise RuntimeError('native output outside bounds')
            errors.append(abs(native-python))
    maximum = float(max(errors))
    if maximum>2e-4:
        raise RuntimeError(f'native/Python candidate mismatch {maximum}')
    return maximum


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidate',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    args = ap.parse_args()
    candidate = json.loads(args.candidate.read_text())
    vector = candidate['params']
    if len(vector)!=9 or not all(.02<=v<=.98 for v in vector):
        raise RuntimeError('candidate violates original nine-parameter bounds')
    for path,sha in candidate['source_sha256'].items():
        if digest(ROOT/path)!=sha:
            raise RuntimeError('candidate source changed '+path)
    args.out.mkdir(parents=True,exist_ok=False)
    lib = build(args.out)
    difference = numeric_check(lib,vector)
    frozen = json.loads(FROZEN.read_text())
    params = {k:[float(f'{v:.6f}') for v in frozen['controllers'][k]['params']]
              for k in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure']}
    params['candidate'] = vector
    models = [ROOT/'data/identified/20261022_231653/identified_params.json',
              ROOT/'data/hac_anchored_identification_20261028_200944/identified_params.json']
    rows = []
    for index,path in enumerate(models):
        plant,_ = load_plant(path)
        for i in range(30):
            c = case(plant,151000+i,[0,.03,.06,.10][i%4],
                     ambient=[25,26,28][i%3],voltage=[23.6,24,24.2][i%3],
                     cold=i>=24,uncertainty=.1,phase=[0,.1,.6][i%3])
            colored_noise(c,[0,.15,.6][i%3],152000+i,.25)
            for name,values in params.items():
                kind = 'HACpurePI4H' if name=='candidate' else name
                result,_ = run(lib,c,kind,values)
                rows.append(dict(model=index,id=name,case=i,cold=c['cold'],
                                 **dict(zip(METRICS,result))))
    frame = pd.DataFrame(rows)
    frame.to_csv(args.out/'exploratory_stress.csv',index=False)
    summary = frame.groupby(['model','cold','id'])[METRICS].mean()
    summary.to_csv(args.out/'exploratory_summary.csv')
    points = []
    for label,values in [('original',params['HACpurePI4H']),('candidate',vector)]:
        for error in [-.25,0,.25]:
            for rate in [-.029296875,0,.029296875]:
                points.append({'id':label,'error_K':error,'rate_K_s':rate,
                               'du':float(evaluate(values,np.array([error]),np.array([rate]))[0])})
    pd.DataFrame(points).to_csv(args.out/'local_response.csv',index=False)
    paths = models+[args.candidate,Path(__file__),ROOT/'bench/tune_hac_robust.py',
                    ROOT/'bench/hac_tuning_kernel.c',FROZEN,ELF,ROOT/'firmware/App/controllers.c']
    payload = {'software_numeric_passed':True,'native_python_max_u_difference':difference,
        'thermal_models_validated':False,'hardware_validated':False,
        'interpretation':'Stress simulation on two imperfect models, not proof of plant accuracy or controller superiority.',
        'source_sha256':{str(p):digest(p) for p in paths}}
    (args.out/'qualification.json').write_text(json.dumps(payload,indent=2)+'\n')
    print(json.dumps(payload),flush=True)
    print(summary.to_string(),flush=True)


if __name__=='__main__':
    main()
