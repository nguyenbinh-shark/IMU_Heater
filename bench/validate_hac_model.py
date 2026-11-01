"""One prospective open-loop validation of a frozen development M3 model.

No parameter fitting from the validation response. Baseline/initial equilibrium
come only from the preheat 5-50 s; the model is frozen before measurement.
"""
import argparse
from dataclasses import replace
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import identify_logs as ident
from hac_parameter_campaign import assert_port_available,summarize

ROOT=Path(__file__).resolve().parents[1]


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def score(model_path,folder):
    model=json.loads(model_path.read_text());ds=ident.load(folder,47.1)
    pre=ds.y[(ds.tm>=5)&(ds.tm<50)]
    if len(pre)<10:raise RuntimeError('insufficient independent preheat baseline')
    ambient=float(pre.mean())
    initial=ds.y.copy();initial[0]=ambient
    prepared=replace(ds,y=initial)
    q={n:model['params'][n] for n in ident.STRUCTURES[-1].names}
    prediction=ident.predict(ident.STRUCTURES[-1],q,model['delay_s'],prepared,ambient,0.)
    errors=prediction-ds.y;heated=ds.tm>=60
    result={'rmse_K':float(np.sqrt(np.mean(errors[heated]**2))),
            'full_rmse_K':float(np.sqrt(np.mean(errors**2))),
            'mean_error_K':float(errors[heated].mean()),'baseline_c':ambient,
            'initial_board_offset_c':0.,'postheat_parameters_fitted':False,
            'gate_rmse_K':.25,'segments':[]}
    for start in [60,660,1260,1860]:
        e=errors[(ds.tm>=start)&(ds.tm<start+600)]
        result['segments'].append({'start_s':start,'rmse_K':float(np.sqrt(np.mean(e**2))),
                                   'mean_error_K':float(e.mean())})
    result['passed']=bool(result['rmse_K']<=.25)
    pd.DataFrame({'t_s':ds.tm,'measured_c':ds.y,'predicted_c':prediction,
                  'error_K':errors}).to_csv(model_path.parent/'validation_prediction.csv',index=False)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--stop-at',required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    frozen=args.out/'frozen_model.json';frozen.write_bytes(args.model.read_bytes())
    files=[frozen,Path(__file__),ROOT/'bench/run_plan.py',ROOT/'bench/wait_rest.py',
           ROOT/'bench/identify_logs.py',ROOT/'firmware/build/imu_heater_rig.elf',
           ROOT/'firmware/App/controllers.c',ROOT/'firmware/App/controllers.h']
    hashes={str(p):digest(p) for p in files}
    plan={'name':'E1b_frozen_model_prospective_validation',
          'description':'New staircase, fixed model; preheat baseline only, no response fitting',
          'expect_vbat':24.,'r_heater_ohm':47.1,'setup':['BOOST 0'],
          'require_precondition':True,'precondition':{'cooldown':True,'tol_K':.3,
            'slope_K_per_min':.05,'stable_window_s':120,'max_wait_s':3600,
            'settle_after_fan_s':60,'ref_window_s':600},
          'host_limits':{'max_temp_c':50,'max_mcu_c':65,'min_vbat':23,
                         'max_vbat':25,'max_telemetry_age_s':3},
          'frozen_model_sha256':digest(frozen),
          'runs':[{'id':'staircase_fresh','mode':'OPEN','duration_s':2460,
                   'events':[[60,'DUTY 0.0075'],[660,'DUTY 0.0125'],
                             [1260,'DUTY 0.005'],[1860,'DUTY 0.015']]}]}
    plan_path=args.out/'plan.json';plan_path.write_text(json.dumps(plan,indent=2))
    hashes[str(plan_path)]=digest(plan_path)
    (args.out/'frozen_inputs.json').write_text(json.dumps(hashes,indent=2))

    def state(status,**extra):
        d={'status':status,'time':dt.datetime.now().astimezone().isoformat(),
           'pid':os.getpid(),'stop_at':args.stop_at,**extra}
        p=args.out/'state.tmp';p.write_text(json.dumps(d,indent=2));p.replace(args.out/'state.json')
        print(json.dumps(d),flush=True)

    def child(command,stage):
        if dt.datetime.now().timestamp()>=dt.datetime.fromisoformat(args.stop_at).timestamp():
            raise RuntimeError('deadline before '+stage)
        if any(digest(Path(p))!=sha for p,sha in hashes.items()):raise RuntimeError('frozen input changed')
        log=args.out/(stage+'.log')
        with log.open('w',encoding='utf-8') as stream:
            proc=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            state('running',stage=stage,runner_pid=proc.pid,log=str(log))
            code=proc.wait()
        text=log.read_text(encoding='utf-8',errors='replace')
        off=[json.loads(x.removeprefix('FINAL_OFF ')) for x in text.splitlines() if x.startswith('FINAL_OFF ')]
        if code or not off or not off[-1].get('verified_off'):
            raise RuntimeError(stage+' failed or heater-off not verified')
        return text

    try:
        assert_port_available()
        text=child([sys.executable,'-X','utf8','-u',str(ROOT/'bench/wait_rest.py'),'--stlink',
                    '--window','1200','--slope','.01','--max-wait','10800',
                    '--log',str(args.out/'rest.csv')],'rest')
        if not any(x.startswith('flat:') for x in text.splitlines()):raise RuntimeError('idle not stable')
        text=child([sys.executable,'-X','utf8','-u',str(ROOT/'bench/run_plan.py'),str(plan_path),
                    '--stlink','--room','26','--yes','--out',str(args.out),
                    '--stop-at',args.stop_at],'measure')
        sessions=[x.removeprefix('Session: ').strip() for x in text.splitlines() if x.startswith('Session: ')]
        if not sessions:raise RuntimeError('measurement session missing')
        session=Path(sessions[-1]);session=session if session.is_absolute() else ROOT/session
        metrics,excluded=summarize(session)
        if excluded or not metrics.precondition_met.all():raise RuntimeError('invalid measurement/precondition')
        folder=next(session.glob('*/meta.json')).parent
        if (pd.read_csv(folder/'G.csv').faults!=0).any():raise RuntimeError('board fault in validation')
        inputs={str(p):digest(p) for p in session.rglob('*') if p.is_file() and p.suffix in ('.csv','.json')}
        (args.out/'measurement_hashes.json').write_text(json.dumps(inputs,indent=2))
        if any(digest(Path(p))!=sha for p,sha in hashes.items()):raise RuntimeError('frozen input changed')
        result=score(frozen,folder)
        (args.out/'result.json').write_text(json.dumps(result,indent=2))
        state('complete',session=str(session),verified_off=True,model_gate_passed=result['passed'],result=result)
    except Exception as exc:
        state('stopped_for_review',error=repr(exc))
        raise


if __name__=='__main__':main()
