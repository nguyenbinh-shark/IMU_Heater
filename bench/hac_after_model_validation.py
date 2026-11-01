"""Tune and compare parameter-only HAC after prospective model validation.

Uses the same simulation/pilot/five-block gates as hac_parameter_campaign.py.
The model-validation owner is allowed to finish without any second SWD owner.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

from hac_parameter_campaign import (ROOT,ELF,FROZEN,assert_port_available,
                                    digest,summarize,wait_pid)
from tune_hac_robust import build,case,colored_noise,load_plant,run
from controllers import HACPurePI4H
from validate_hac_model import score


class Campaign:
    def __init__(self,out,stop):
        self.out=out;self.stop=stop
        self.deadline=dt.datetime.fromisoformat(stop).timestamp()

    def state(self,status,**details):
        payload={'status':status,'time':dt.datetime.now().astimezone().isoformat(),
                 'supervisor_pid':os.getpid(),'stop_at':self.stop,**details}
        p=self.out/'state.tmp';p.write_text(json.dumps(payload,indent=2));p.replace(self.out/'state.json')
        print(json.dumps(payload),flush=True)

    def command(self,command,stage):
        if dt.datetime.now().timestamp()>=self.deadline:raise RuntimeError('deadline before '+stage)
        for path,sha in self.hashes.items():
            if digest(path)!=sha:raise RuntimeError('frozen input changed: '+path)
        log=self.out/(stage+'.log')
        with log.open('w',encoding='utf-8') as stream:
            process=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            self.state('running',stage=stage,pid=process.pid,log=str(log))
            code=process.wait()
        text=log.read_text(encoding='utf-8',errors='replace')
        if code:raise RuntimeError(f'{stage} exit={code}; see {log}')
        return text

    def measure(self,plan,stage):
        text=self.command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/run_plan.py'),
            str(plan),'--stlink','--room','26','--yes','--seed','20261028',
            '--out',str(self.out),'--stop-at',self.stop],stage)
        if any(x in text for x in ['Stopping','Traceback','Interrupted','Scheduled deadline reached']):
            raise RuntimeError(stage+' did not finish cleanly')
        off=[json.loads(x.removeprefix('FINAL_OFF ')) for x in text.splitlines() if x.startswith('FINAL_OFF ')]
        if not off or not off[-1]['verified_off']:raise RuntimeError(stage+' heater-off missing')
        paths=[x.removeprefix('Session: ').strip() for x in text.splitlines() if x.startswith('Session: ')]
        if not paths:raise RuntimeError('session missing')
        session=Path(paths[-1]);session=session if session.is_absolute() else ROOT/session
        metrics,excluded=summarize(session)
        metrics.to_csv(self.out/(stage+'_metrics.csv'),index=False)
        inputs={str(p):digest(p) for p in session.rglob('*') if p.is_file() and p.suffix in ('.csv','.json')}
        (self.out/(stage+'_input_hashes.json')).write_text(json.dumps(inputs,indent=2))
        if excluded or not metrics.precondition_met.all():raise RuntimeError(stage+' invalid logs/preconditions')
        return metrics,session


def validate_completed_model(folder,out):
    state=json.loads((folder/'state.json').read_text())
    if state.get('status')!='complete' or state.get('model_gate_passed') is not True or state.get('verified_off') is not True:
        raise RuntimeError('prospective model validation has not passed with verified shutdown')
    for manifest in ['frozen_inputs.json','additional_source_hashes.json','measurement_hashes.json']:
        checks=json.loads((folder/manifest).read_text())
        for path,sha in checks.items():
            if digest(path)!=sha:raise RuntimeError('model validation provenance mismatch: '+path)
    session=Path(state['session']);metrics,excluded=summarize(session)
    if excluded or not metrics.precondition_met.all():raise RuntimeError('model validation logs invalid')
    shutdowns=sorted(session.glob('shutdown_*.json'))
    if not shutdowns or not json.loads(shutdowns[-1].read_text()).get('verified_off'):
        raise RuntimeError('model validation shutdown evidence missing')
    model=folder/'frozen_model.json'
    trial=next(session.glob('*/meta.json')).parent
    if (pd.read_csv(trial/'G.csv').faults!=0).any():raise RuntimeError('fault in model validation')
    rescored=score(model,trial)
    if not rescored['passed'] or rescored['postheat_parameters_fitted']:
        raise RuntimeError('independent recomputation of prospective model gate failed')
    original=json.loads((folder/'result.json').read_text())
    if not np.isclose(rescored['rmse_K'],original['rmse_K'],atol=1e-12,rtol=0):
        raise RuntimeError('model validation score differs')
    value=json.loads(model.read_text())
    value.update(status='prospectively_validated',validation_dir=str(folder),
                 validation_result_sha256=digest(folder/'result.json'))
    accepted=out/'accepted_model.json';accepted.write_text(json.dumps(value,indent=2))
    (out/'model_validation_recomputed.json').write_text(json.dumps(rescored,indent=2))
    return accepted


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--validation-dir',type=Path,required=True)
    ap.add_argument('--wait-pid',type=int)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--stop-at',required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    c=Campaign(args.out,args.stop_at)
    sources=[Path(__file__),ROOT/'bench/hac_parameter_campaign.py',ROOT/'bench/validate_hac_model.py',
        ROOT/'bench/tune_hac_robust.py',ROOT/'bench/hac_tuning_kernel.c',ROOT/'bench/run_plan.py',
        ROOT/'bench/wait_rest.py',ROOT/'sim/controllers.py',ROOT/'sim/plant.py',
        ROOT/'firmware/App/controllers.c',ROOT/'firmware/App/controllers.h',ELF,FROZEN]
    c.hashes={str(p):digest(p) for p in sources}
    (args.out/'source_hashes.json').write_text(json.dumps(c.hashes,indent=2))
    try:
        c.state('waiting_for_model_validation',wait_pid=args.wait_pid,validation_dir=str(args.validation_dir))
        if args.wait_pid is not None:wait_pid(args.wait_pid,c.deadline)
        model=validate_completed_model(args.validation_dir,args.out)
        c.hashes[str(model)]=digest(model)
        (args.out/'source_hashes.json').write_text(json.dumps(c.hashes,indent=2))
        assert_port_available()
        tuning=args.out/'tuning'
        c.command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/tune_hac_robust.py'),
            '--out',str(tuning),'--plant',str(model),'--maxiter','250','--population','64',
            '--seeds','40','41','42','--stable-v2','--colored-v3','--rms-priority',
            '--holdout-seed-base','81000'],'tune')
        candidate=json.loads((tuning/'candidate_params.json').read_text())['controllers']['HACpurePI4H']['params']
        candidate=[float(f'{v:.6f}') for v in candidate]
        if len(candidate)!=9 or not all(.02<=v<=.98 for v in candidate):raise RuntimeError('invalid SQM parameters')
        controller=HACPurePI4H(candidate)
        if not all(np.all(np.diff(g)>0) for g in [controller.s_e,controller.s_d]):raise RuntimeError('SQM knot order')
        frozen=json.loads(FROZEN.read_text());checks=args.out/'wire_check';checks.mkdir()
        lib=build(checks);plant,_=load_plant(model);rows=[]
        for i in range(24):
            case_i=case(plant,91000+i,[.03,.06,.10][i%3],ambient=[25.,26.,28.][i%3],
                        voltage=[23.6,24.,24.2][i%3],cold=False,uncertainty=.1)
            colored_noise(case_i,[0.,.15,.6][(i//3)%3],133000+i,.25)
            for name in ['PI','FuzzypurePI4H','HAC_candidate']:
                vector=candidate if name=='HAC_candidate' else [float(f'{v:.6f}') for v in frozen['controllers'][name]['params']]
                kind='HACpurePI4H' if name=='HAC_candidate' else name
                value,_=run(lib,case_i,kind,vector)
                rows.append(dict(id=name,seed=91000+i,rms=value[0],activity=value[1],ready=value[2],overshoot=value[3]))
        probe=pd.DataFrame(rows);probe.to_csv(checks/'independent_wire_validation.csv',index=False)
        avg=probe.groupby('id').mean(numeric_only=True);hc=avg.loc['HAC_candidate']
        if hc.rms>1.15*min(avg.loc['PI','rms'],avg.loc['FuzzypurePI4H','rms']) or \
           hc.activity>.8*min(avg.loc['PI','activity'],avg.loc['FuzzypurePI4H','activity']) or \
           (probe[probe.id=='HAC_candidate'].ready>=900).any():raise RuntimeError('independent rounded-parameter simulation gate failed')
        wire=args.out/'candidate_wire_params.json'
        wire.write_text(json.dumps({'controller':'HACpurePI4H','params':candidate,
            'firmware_sha256':digest(ELF),'source_candidate':str(tuning/'candidate_params.json')},indent=2))
        runs=[{'id':'HAC_candidate','mode':'CTRL','ctrl':'HACpurePI4H','params':candidate,'sp':40.,'duration_s':900}]
        for name,label in [('PI','PI_original'),('FuzzypurePI4H','FC_original'),
                           ('HACpure','HAC_u_original'),('HACpurePI4H','HAC_original')]:
            runs.append({'id':label,'mode':'CTRL','ctrl':name,'params':frozen['controllers'][name]['params'],
                         'sp':40.,'duration_s':900})
        base={'name':'E5_HAC_parameter_pilot_validated_model','description':'Nine SQM parameters only; references frozen',
            'expect_vbat':24.,'r_heater_ohm':47.1,'setup':['BOOST 0'],'randomize':True,'repeats':1,
            'require_precondition':True,'precondition':{'cooldown':True,'tol_K':.3,'slope_K_per_min':.05,
                'stable_window_s':120,'max_wait_s':3600,'settle_after_fan_s':60,'ref_window_s':600},
            'host_limits':{'max_temp_c':45,'max_mcu_c':65,'min_vbat':23,'max_vbat':25,'max_telemetry_age_s':3},
            'parameter_source':str(wire),'runs':runs}
        pilot=args.out/'pilot_plan.json';pilot.write_text(json.dumps(base,indent=2))
        validation=args.out/'validation_plan.json'
        validation.write_text(json.dumps({**base,'name':'E5_HAC_parameter_validation_validated_model',
            'description':'Five fresh randomized blocks; pilot excluded','repeats':5,
            'runs':[r for r in runs if r['id']!='HAC_original']},indent=2))
        for p in [wire,pilot,validation]:c.hashes[str(p)]=digest(p)
        (args.out/'source_hashes.json').write_text(json.dumps(c.hashes,indent=2))
        rest=c.command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/wait_rest.py'),'--stlink',
            '--window','1200','--slope','.01','--max-wait','10800','--log',str(args.out/'rest_before_pilot.csv')],'rest_before_pilot')
        off=[json.loads(x.removeprefix('FINAL_OFF ')) for x in rest.splitlines() if x.startswith('FINAL_OFF ')]
        if not any(x.startswith('flat:') for x in rest.splitlines()) or not off or not off[-1].get('verified_off'):
            raise RuntimeError('rest before pilot not stable or shutdown not verified')
        metrics,session=c.measure(pilot,'pilot');av=metrics.groupby('id').mean(numeric_only=True)
        hc=av.loc['HAC_candidate'];refs=av.loc[['PI_original','FC_original']]
        passed=bool(hc.ss_rms_K<=1.15*refs.ss_rms_K.min() and hc.u_tv_per_min<=.8*refs.u_tv_per_min.min()
                    and hc.overshoot_K<=.75 and np.isfinite(hc.ready_s))
        c.state('pilot_complete',session=str(session),pilot_gate_passed=passed,metrics=av.to_dict())
        if not passed:raise RuntimeError('pilot quality gate failed')
        metrics,session=c.measure(validation,'validation');av=metrics.groupby('id').mean(numeric_only=True)
        hc=av.loc['HAC_candidate'];refs=av.loc[['PI_original','FC_original']]
        passed=bool(hc.ss_rms_K<=refs.ss_rms_K.min() and hc.u_tv_per_min<refs.u_tv_per_min.min()
                    and metrics[metrics.id=='HAC_candidate'].overshoot_K.max()<=1.
                    and metrics[metrics.id=='HAC_candidate'].in_band_fraction.min()>=.995)
        c.state('validation_complete',session=str(session),engineering_trend_passed=passed,
                metrics=av.to_dict(),note='Root must inspect paired uncertainty, raw curves and invariants before goal completion')
    except Exception as exc:
        c.state('stopped_for_review',error=repr(exc))
        raise


if __name__=='__main__':main()
