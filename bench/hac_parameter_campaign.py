"""Wait for the active E1 campaign, identify, tune nine HAC parameters, and test.

No firmware/controller-structure edits. The historical E3a data is immutable.
Pilot -> five fresh comparison blocks only if pilot quality/safety gates pass.
"""
import argparse
import ctypes
from ctypes import wintypes
import datetime as dt
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import time

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'bench'),str(ROOT/'sim')]
from analyze_runs import run_metrics,block_of
from data import load_run
from tune_hac_robust import build,case,colored_noise,run,load_plant
from controllers import HACPurePI4H
from protocol import CTRL_IDS

TZ=dt.timezone(dt.timedelta(hours=7))
FROZEN=ROOT/'sim/results/pure_pi4h_fc/tuned_params.json'
ELF=ROOT/'firmware/build/imu_heater_rig.elf'
SHORT_PULSES=ROOT/'data/heat/20261022_195804'


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def assert_port_available(port=16666):
    # A Windows connect() to an unused localhost port can time out instead of
    # returning ConnectionRefusedError. Exclusive bind checks ownership without
    # relying on TCP timeout behaviour or talking to another debug server.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
        if sys.platform=='win32':
            probe.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        try:probe.bind(('127.0.0.1',port))
        except OSError as exc:
            raise RuntimeError(f'ST-Link port {port} is unavailable; inspect its owner') from exc


def wait_pid(pid,deadline):
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    api.OpenProcess.restype=wintypes.HANDLE
    api.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    api.WaitForSingleObject.restype=wintypes.DWORD
    api.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=api.OpenProcess(0x100000,False,pid)
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    try:
        while True:
            status=api.WaitForSingleObject(handle,1000)
            if status==0:return
            if status!=258:raise RuntimeError(f'process wait failed: {status}')
            if time.time()>=deadline:raise RuntimeError('deadline reached while waiting for existing E1 owner')
    finally:api.CloseHandle(handle)


def summarize(session):
    info=json.loads((session/'session.json').read_text())
    expected={(r['id'],b) for r in info['plan']['runs'] for b in range(info['plan'].get('repeats',1))}
    groups={};excluded=[]
    for path in sorted(session.glob('*/meta.json')):
        meta=json.loads(path.read_text())
        if meta.get('status')!='ok':excluded.append([path.parent.name,meta.get('status')]);continue
        stamps=pd.read_csv(path.parent/'C.csv',usecols=['t_ms']).t_ms.to_numpy()/1000-meta['device_t0_s']
        stamps=stamps[(stamps>=0)&(stamps<meta['run']['duration_s'])]
        gap=np.diff(stamps)
        if not len(gap) or np.any(gap<=0) or gap.max()>2:
            excluded.append([path.parent.name,'timestamp gap']);continue
        if stamps[0]>2 or stamps[-1]<meta['run']['duration_s']-2:
            excluded.append([path.parent.name,'incomplete time coverage']);continue
        if meta.get('device_t1_s',0)-meta['device_t0_s']<meta['run']['duration_s']:
            excluded.append([path.parent.name,'recorded run duration too short']);continue
        key=(meta['run']['id'],block_of(path.parent.name))
        groups.setdefault(key,[]).append(path.parent)
    if set(groups)!=expected or any(len(v)!=1 for v in groups.values()):
        raise RuntimeError('session missing or duplicate valid run(s); no success inferred')
    rows=[]
    for key in sorted(expected):
        path=groups[key][0];data=load_run(str(path));m=run_metrics(data,47.1)
        configured=next(r for r in info['plan']['runs'] if r['id']==key[0])
        if configured.get('mode')=='CTRL' and 'params' in configured:
            meta=data['meta'];kind=configured['ctrl']
            if meta['params']!=configured['params'] or meta['controller']!=kind:
                raise RuntimeError('logged parameters differ from the frozen trial plan')
            wire='CTRL '+str(CTRL_IDS[kind])+' '+' '.join(f'{p:.6f}' for p in configured['params'])
            events=data['events']
            sent=events[(events['dir']=='>') & events.text.str.startswith('CTRL ')]
            if sent.text.tolist()!=[wire]:raise RuntimeError('controller wire command mismatch')
            ctrl=data['C'][data['C']['mode']==3]
            if not (ctrl.ctrl==CTRL_IDS[kind]).all() or not (ctrl.ff==0).all():
                raise RuntimeError('board controller ID or FF mismatch')
            if (data['G'].faults!=0).any():raise RuntimeError('fault observed in a trial marked ok')
        c=data['C'];ss=c[(c.t>=600)&(c.t<900)]
        m.update(block=key[1],precondition_met=data['meta'].get('precondition_met'),
                 in_band_fraction=float((np.abs(ss.temp-40)<=.5).mean()))
        rows.append(m)
    return pd.DataFrame(rows),excluded


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    prior_mode=ap.add_mutually_exclusive_group(required=True)
    prior_mode.add_argument('--wait-pid',type=int)
    prior_mode.add_argument('--e1-complete',action='store_true',
                           help='Review and continue a completed E1 session without a live owner to wait on')
    ap.add_argument('--prior-state',type=Path,required=True)
    ap.add_argument('--e1-session',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--stop-at',required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    deadline=dt.datetime.fromisoformat(args.stop_at).timestamp()
    provenance={str(p.relative_to(ROOT)):digest(p) for p in [FROZEN,ELF,
        ROOT/'firmware/App/controllers.c',ROOT/'firmware/App/controllers.h',
        ROOT/'sim/controllers.py',ROOT/'bench/tune_hac_robust.py',ROOT/'bench/hac_tuning_kernel.c',
        ROOT/'bench/run_plan.py',ROOT/'bench/hac_parameter_campaign.py',ROOT/'bench/identify_logs.py',
        ROOT/'bench/wait_rest.py']}
    for path in SHORT_PULSES.rglob('*'):
        if path.is_file() and path.suffix in ('.csv','.json'):
            provenance[str(path.relative_to(ROOT))]=digest(path)
    (args.out/'source_hashes.json').write_text(json.dumps(provenance,indent=2))
    def state(status,**details):
        payload={'status':status,'time':dt.datetime.now(TZ).isoformat(),
                 'stop_at':args.stop_at,'supervisor_pid':__import__('os').getpid(),**details}
        temp=args.out/'state.tmp';temp.write_text(json.dumps(payload,indent=2));temp.replace(args.out/'state.json')
        print(json.dumps(payload),flush=True)
    def command(cmd,stage):
        if time.time()>=deadline:raise RuntimeError('campaign deadline reached before '+stage)
        log=args.out/(stage+'.log')
        with log.open('w',encoding='utf-8') as stream:
            child=subprocess.Popen(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            state('running',stage=stage,pid=child.pid,log=str(log))
            code=child.wait()
        text=log.read_text(encoding='utf-8',errors='replace')
        if code:raise RuntimeError(f'{stage} exit={code}; see {log}')
        return text
    def measure(plan,stage):
        text=command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/run_plan.py'),str(plan),
                      '--stlink','--room','26','--yes','--seed','20261028','--out',str(args.out),
                      '--stop-at',args.stop_at],stage)
        if any(x in text for x in ['Stopping','Traceback','Interrupted','Scheduled deadline reached']):
            raise RuntimeError(f'{stage} stopped; no continuation until review')
        off=[json.loads(s.removeprefix('FINAL_OFF ')) for s in text.splitlines() if s.startswith('FINAL_OFF ')]
        if not off or not off[-1]['verified_off']:raise RuntimeError(stage+' final heater-off not verified')
        sessions=[s.removeprefix('Session: ').strip() for s in text.splitlines() if s.startswith('Session: ')]
        if not sessions:raise RuntimeError(stage+' did not record session')
        session=Path(sessions[-1]);session=session if session.is_absolute() else ROOT/session
        metrics,excluded=summarize(session)
        metrics.to_csv(args.out/(stage+'_metrics.csv'),index=False)
        inputs={str(path.relative_to(ROOT)):digest(path) for path in session.rglob('*')
                if path.is_file() and path.suffix in ('.csv','.json')}
        (args.out/(stage+'_input_hashes.json')).write_text(json.dumps(inputs,indent=2))
        if not metrics.precondition_met.all():raise RuntimeError(stage+' has failed preconditions')
        return metrics,session
    try:
        state('validating_completed_E1' if args.e1_complete else 'waiting_for_E1_owner',
              wait_pid=args.wait_pid,prior_state=str(args.prior_state),
              e1_session=str(args.e1_session),constraints='only nine SQM parameters; firmware and other controllers frozen')
        if args.wait_pid is not None:wait_pid(args.wait_pid,deadline)
        prior=json.loads(args.prior_state.read_text())
        if prior.get('status')!='complete':raise RuntimeError('prior E1 campaign did not finish cleanly')
        summarize(args.e1_session)
        inputs={str(path.relative_to(ROOT)):digest(path) for path in args.e1_session.rglob('*')
                if path.is_file() and path.suffix in ('.csv','.json')}
        (args.out/'E1_input_hashes.json').write_text(json.dumps(inputs,indent=2))
        shutdowns=sorted(args.e1_session.glob('shutdown_*.json'))
        if not shutdowns or not json.loads(shutdowns[-1].read_text()).get('verified_off'):
            raise RuntimeError('E1 heater-off confirmation missing')
        assert_port_available()
        for name,sha in provenance.items():
            if digest(ROOT/name)!=sha:raise RuntimeError('frozen source changed while waiting: '+name)
        # Long steps constrain steady/slow dynamics; the exact short pulses
        # retain excitation of the fast heater-to-die path. Neither replaces
        # the untouched E1 staircase used for prospective validation.
        fit=[SHORT_PULSES]+[next(args.e1_session.glob(f'{i:02d}_*/meta.json')).parent for i in range(3)]
        val=next(args.e1_session.glob('03_*/meta.json')).parent
        model=args.out/'identified_E1'
        command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/identify_logs.py'),
                 '--fit',*[str(p) for p in fit],'--val',str(val),'--r-heater','47.1','--room','26',
                 '--out',str(model)],'identify_E1')
        scores=pd.read_csv(model/'models.csv');m3=scores[scores.model=='M3'].iloc[0]
        if not np.isfinite(m3.rmse_val) or m3.rmse_val>.25:
            raise RuntimeError('E1 held-out model RMSE above 0.25 K; inspect before tuning')
        tuning=args.out/'tuning_E1'
        command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/tune_hac_robust.py'),
                 '--out',str(tuning),'--plant',str(model/'identified_params.json'),
                 '--maxiter','250','--population','64','--seeds','40','41','42',
                 '--stable-v2','--colored-v3','--rms-priority','--holdout-seed-base','81000'],'tune_E1')
        candidate=json.loads((tuning/'candidate_params.json').read_text())['controllers']['HACpurePI4H']['params']
        candidate=[float(f'{p:.6f}') for p in candidate]
        if len(candidate)!=9 or not all(.02<=p<=.98 for p in candidate):raise RuntimeError('invalid SQM bounds')
        ctrl=HACPurePI4H(candidate)
        if not all(np.all(np.diff(g)>0) for g in [ctrl.s_e,ctrl.s_d]):raise RuntimeError('SQM knots not ordered')
        frozen=json.loads(FROZEN.read_text())
        checks=args.out/'wire_check';checks.mkdir();lib=build(checks);plant,_=load_plant(model/'identified_params.json')
        probe_rows=[]
        for i in range(24):
            c=case(plant,91000+i,[.03,.06,.10][i%3],ambient=[25.,26.,28.][i%3],
                   voltage=[23.6,24.,24.2][i%3],cold=False,uncertainty=.1)
            colored_noise(c,[0.,.15,.6][(i//3)%3],133000+i,.25)
            for name in ['PI','FuzzypurePI4H','HAC_candidate']:
                vector=candidate if name=='HAC_candidate' else [float(f'{p:.6f}') for p in frozen['controllers'][name]['params']]
                kind='HACpurePI4H' if name=='HAC_candidate' else name
                value,_=run(lib,c,kind,vector)
                probe_rows.append(dict(id=name,seed=91000+i,rms=value[0],activity=value[1],ready=value[2],overshoot=value[3]))
        probe=pd.DataFrame(probe_rows);probe.to_csv(checks/'independent_wire_validation.csv',index=False)
        avg=probe.groupby('id').mean(numeric_only=True);ch=avg.loc['HAC_candidate']
        if ch.rms>1.15*min(avg.loc['PI','rms'],avg.loc['FuzzypurePI4H','rms']) or \
           ch.activity>.8*min(avg.loc['PI','activity'],avg.loc['FuzzypurePI4H','activity']) or \
           (probe[probe.id=='HAC_candidate'].ready>=900).any():
            raise RuntimeError('candidate did not pass rounded-parameter noisy warm-board simulation gate')
        (args.out/'candidate_wire_params.json').write_text(json.dumps({'controller':'HACpurePI4H','params':candidate,
            'firmware_sha256':digest(ELF),'source_candidate':str(tuning/'candidate_params.json')},indent=2))
        runs=[{'id':'HAC_candidate','mode':'CTRL','ctrl':'HACpurePI4H','params':candidate,'sp':40.,'duration_s':900}]
        for name in ['PI','FuzzypurePI4H','HACpure','HACpurePI4H']:
            label={'PI':'PI_original','FuzzypurePI4H':'FC_original','HACpure':'HAC_u_original',
                   'HACpurePI4H':'HAC_original'}[name]
            runs.append({'id':label,'mode':'CTRL','ctrl':name,'params':frozen['controllers'][name]['params'],
                         'sp':40.,'duration_s':900})
        base={'name':'E5_HAC_parameter_pilot_24V','description':'Exploratory parameter-only HAC revision; all references frozen',
              'expect_vbat':24.,'r_heater_ohm':47.1,'setup':['BOOST 0'],'randomize':True,'repeats':1,
              'require_precondition':True,'precondition':{'cooldown':True,'tol_K':.3,'slope_K_per_min':.05,
              'stable_window_s':120,'max_wait_s':3600,'settle_after_fan_s':60,'ref_window_s':600},
              'host_limits':{'max_temp_c':45,'max_mcu_c':65,'min_vbat':23,'max_vbat':25,'max_telemetry_age_s':3},
              'parameter_source':str(args.out/'candidate_wire_params.json'),'runs':runs}
        pilot=args.out/'pilot_plan.json';pilot.write_text(json.dumps(base,indent=2))
        validation={**base,'name':'E5_HAC_parameter_validation_24V','repeats':5,
                    'description':'Independent five randomized blocks; candidate fixed before hardware pilot',
                    'runs':[r for r in runs if r['id']!='HAC_original']}
        validation_path=args.out/'validation_plan.json';validation_path.write_text(json.dumps(validation,indent=2))
        command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/wait_rest.py'),'--stlink',
                 '--window','1200','--slope','.01','--max-wait','10800','--log',str(args.out/'rest_before_pilot.csv')],
                'rest_before_pilot')
        metrics,session=measure(pilot,'pilot')
        av=metrics.groupby('id').mean(numeric_only=True);hc=av.loc['HAC_candidate']
        refs=av.loc[['PI_original','FC_original']]
        passed=(hc.ss_rms_K<=1.15*refs.ss_rms_K.min() and hc.u_tv_per_min<=.8*refs.u_tv_per_min.min()
                and hc.overshoot_K<=.75 and np.isfinite(hc.ready_s))
        state('pilot_complete',session=str(session),pilot_gate_passed=bool(passed),metrics=av.to_dict())
        if not passed:raise RuntimeError('pilot did not meet quality gate; leave parameters for review, do not claim improvement')
        metrics,session=measure(validation_path,'validation')
        av=metrics.groupby('id').mean(numeric_only=True);hc=av.loc['HAC_candidate'];refs=av.loc[['PI_original','FC_original']]
        passed=(hc.ss_rms_K<=refs.ss_rms_K.min() and hc.u_tv_per_min<refs.u_tv_per_min.min()
                and metrics[metrics.id=='HAC_candidate'].overshoot_K.max()<=1.
                and metrics[metrics.id=='HAC_candidate'].in_band_fraction.min()>=.995)
        state('validation_complete',session=str(session),engineering_trend_passed=bool(passed),
              metrics=av.to_dict(),note='Root agent must inspect run-level results and paired uncertainty before goal completion')
    except Exception as exc:
        state('stopped_for_review',error=repr(exc))
        raise


if __name__=='__main__':main()
