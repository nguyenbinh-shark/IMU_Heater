"""Prepare/run an exploratory nine-SQM pilot without claiming a validated plant.

The failed prospective-model protocol remains failed and immutable. This is a
separate direct parameter experiment, followed by independent comparison blocks
only after review of a successful pilot. Preparation never opens hardware.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from hac_parameter_campaign import FROZEN,ELF,digest,assert_port_available
from hac_after_model_validation import Campaign


def stress_gate(folder):
    quality = json.loads((folder/'qualification.json').read_text())
    if quality.get('software_numeric_passed') is not True:
        raise RuntimeError('software numeric qualification missing')
    for path,sha in quality['source_sha256'].items():
        if digest(path)!=sha:
            raise RuntimeError('qualification source mismatch '+path)
    rows = pd.read_csv(folder/'exploratory_stress.csv')
    warm = rows[~rows.cold]
    details = {}
    for model,frame in warm.groupby('model'):
        expected = {(name,i) for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure','candidate'] for i in range(24)}
        if len(frame)!=len(expected) or set(zip(frame.id,frame['case']))!=expected:
            raise RuntimeError('incomplete or duplicate exploratory stress cases')
        avg = frame.groupby('id').mean(numeric_only=True)
        refs = avg.loc[['PI','FuzzypurePI4H']]
        hc = avg.loc['candidate']
        trials = frame[frame.id=='candidate']
        passed = bool(hc.ss_rms_K<=1.15*refs.ss_rms_K.min()
                      and hc.u_tv_per_min<=.8*refs.u_tv_per_min.min()
                      and trials.ready_s.max()<900 and trials.overshoot_K.max()<=.75)
        details[str(model)] = {'passed':passed,'rms_K':hc.ss_rms_K,
            'best_reference_rms_K':refs.ss_rms_K.min(),'activity':hc.u_tv_per_min,
            'max_overshoot_K':trials.overshoot_K.max()}
    if len(details)!=2 or not all(x['passed'] for x in details.values()):
        raise RuntimeError('exploratory warm-start stress gate failed '+str(details))
    return details


def prepare(args):
    gate = stress_gate(args.qualification)
    candidate = json.loads(args.candidate.read_text())
    vector = candidate['params']
    if len(vector)!=9 or not all(.02<=v<=.98 and v==float(f'{v:.6f}') for v in vector):
        raise RuntimeError('candidate must have nine bounded, wire-rounded SQM parameters')
    for path,sha in candidate['source_sha256'].items():
        if digest(ROOT/path)!=sha:
            raise RuntimeError('candidate source mismatch '+path)
    args.out.mkdir(parents=True,exist_ok=False)
    frozen = json.loads(FROZEN.read_text())
    runs = [{'id':'HAC_candidate','mode':'CTRL','ctrl':'HACpurePI4H','params':vector,'sp':40.,'duration_s':900,'fan':0}]
    for name,label in [('PI','PI_original'),('FuzzypurePI4H','FC_original'),
                       ('HACpure','HAC_u_original'),('HACpurePI4H','HAC_original')]:
        runs.append({'id':label,'mode':'CTRL','ctrl':name,
            'params':frozen['controllers'][name]['params'],'sp':40.,'duration_s':900,'fan':0})
    base = {'name':'E5_directSQM_pilot','description':'Exploratory parameter-only hardware pilot; no validated thermal model claim',
        'environment':{'room_reported_c':26,'room_source':'reported condition, no independent ambient thermometer',
                       'supply_nominal_V':24,'fan':'off, including cooldown'},
        'expect_vbat':24,'r_heater_ohm':47.1,'setup':['BOOST 0'],
        'randomize':True,'repeats':1,'require_precondition':True,
        'precondition':{'cooldown':True,'cooldown_fan':0,'tol_K':.3,'slope_K_per_min':.05,
                        'stable_window_s':120,'max_wait_s':3600,'settle_after_fan_s':60,'ref_window_s':600},
        'host_limits':{'max_temp_c':45,'max_mcu_c':65,'min_vbat':23,'max_vbat':25,'max_telemetry_age_s':3},
        'parameter_source':str(args.candidate.resolve()),'runs':runs}
    pilot = args.out/'pilot_plan.json'
    pilot.write_text(json.dumps(base,indent=2)+'\n')
    validation = args.out/'validation_plan.json'
    validation.write_text(json.dumps({**base,'name':'E5_directSQM_validation','repeats':5,
        'description':'Five fresh randomized comparison blocks; exploratory pilot excluded',
        'runs':[r for r in runs if r['id']!='HAC_original']},indent=2)+'\n')
    protocol = {'candidate':str(args.candidate.resolve()),'qualification':str(args.qualification.resolve()),
        'warm_stress_gate':gate,'not_before':'2026-10-29T10:30:00+07:00',
        'design_scope':'Match the existing warm-board E3a comparison conditions, not cold startup',
        'cold_start_limit':'Exploratory cold-start overshoot reached 1.625 K; no cold-start superiority claim',
        'prior_model_gate':'Failed; no model is accepted or relabeled as validated',
        'hardware_entry':'Fresh no-heat flash/sensor/PWM check; 1200 s flat rest; all trial preconditions required',
        'pilot_gate':{'rms_best_reference_ratio_max':1.15,'activity_best_reference_ratio_max':.8,
                      'overshoot_K_max':.75,'ready_s_max_exclusive':900},
        'validation_gate':{'rms_no_worse_than_both_PI_FC':True,'activity_lower_than_both_PI_FC':True,
                           'max_candidate_overshoot_K':1.,'min_candidate_last300s_inband_fraction':.995},
        'completion':'Requires raw-curve review, paired block uncertainty, parameter/firmware provenance, and verified final shutdown; script completion alone does not complete goal'}
    protocol_file = args.out/'protocol.json'
    protocol_file.write_text(json.dumps(protocol,indent=2)+'\n')
    paths = [args.candidate.resolve(),args.qualification/'qualification.json',args.qualification/'exploratory_stress.csv',
        pilot,validation,protocol_file,Path(__file__),FROZEN,ELF,ROOT/'firmware/App/controllers.c',
        ROOT/'firmware/App/controllers.h',ROOT/'bench/run_plan.py',ROOT/'bench/wait_rest.py',
        ROOT/'bench/stlink_smoke.py',ROOT/'bench/stlink_transport.py',ROOT/'bench/rig.py',ROOT/'bench/protocol.py',
        ROOT/'bench/hac_parameter_campaign.py',ROOT/'bench/hac_after_model_validation.py']
    manifest = {str(p.resolve()):digest(p) for p in paths}
    (args.out/'source_hashes.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (args.out/'state.json').write_text(json.dumps({'status':'ready_offline','hardware_started':False,
        'not_before':protocol['not_before'],'protocol':str(protocol_file.resolve()),
        'time':dt.datetime.now().astimezone().isoformat()},indent=2)+'\n')
    print('Prepared; no hardware opened:',args.out)


def execute(args):
    c = Campaign(args.out,args.stop_at)
    c.hashes = json.loads((args.out/'source_hashes.json').read_text())
    protocol = json.loads((args.out/'protocol.json').read_text())
    if dt.datetime.now().timestamp()<dt.datetime.fromisoformat(protocol['not_before']).timestamp():
        raise RuntimeError('user will reconnect hardware after 10:30; hardware work deferred')
    for path,sha in c.hashes.items():
        if digest(path)!=sha:
            raise RuntimeError('frozen source mismatch '+path)
    if args.stage=='validation':
        state = json.loads((args.out/'state.json').read_text())
        if state.get('status')!='pilot_complete' or state.get('pilot_gate_passed') is not True:
            raise RuntimeError('validation requires completed successful pilot and root review')
    try:
        assert_port_available()
        c.command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/stlink_smoke.py'),'--seconds','2'],'fresh_no_heat_check_'+args.stage)
        rest = c.command([sys.executable,'-X','utf8','-u',str(ROOT/'bench/wait_rest.py'),'--stlink',
            '--window','1200','--slope','.01','--max-wait','10800',
            '--log',str(args.out/('rest_before_'+args.stage+'.csv'))],'rest_before_'+args.stage)
        off = [json.loads(x.removeprefix('FINAL_OFF ')) for x in rest.splitlines() if x.startswith('FINAL_OFF ')]
        if not any(x.startswith('flat:') for x in rest.splitlines()) or not off or not off[-1].get('verified_off'):
            raise RuntimeError('stable rest or verified shutdown missing')
        metrics,session = c.measure(args.out/(args.stage+'_plan.json'),args.stage)
        avg = metrics.groupby('id').mean(numeric_only=True)
        hc,refs = avg.loc['HAC_candidate'],avg.loc[['PI_original','FC_original']]
        trials = metrics[metrics.id=='HAC_candidate']
        if args.stage=='pilot':
            passed = bool(hc.ss_rms_K<=1.15*refs.ss_rms_K.min()
                and hc.u_tv_per_min<=.8*refs.u_tv_per_min.min()
                and hc.overshoot_K<=.75 and np.isfinite(hc.ready_s) and hc.ready_s<900)
            c.state('pilot_complete',session=str(session),pilot_gate_passed=passed,
                    metrics=avg.to_dict(),next='Root reviews curves before starting independent validation')
        else:
            passed = bool(hc.ss_rms_K<=refs.ss_rms_K.min() and hc.u_tv_per_min<refs.u_tv_per_min.min()
                          and trials.overshoot_K.max()<=1 and trials.in_band_fraction.min()>=.995)
            c.state('validation_complete',session=str(session),engineering_trend_passed=passed,
                    metrics=avg.to_dict(),note=protocol['completion'])
    except Exception as exc:
        c.state('stopped_for_review',error=repr(exc))
        raise


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--stage',choices=['prepare','pilot','validation'],default='prepare')
    ap.add_argument('--candidate',type=Path)
    ap.add_argument('--qualification',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--stop-at')
    args = ap.parse_args()
    if args.stage=='prepare':
        if args.candidate is None or args.qualification is None:
            ap.error('prepare requires candidate and qualification')
        prepare(args)
    else:
        if args.stop_at is None:
            ap.error('hardware stages require an explicit stop-at')
        execute(args)
