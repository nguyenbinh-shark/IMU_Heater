"""Independent completed-session audit, paired comparisons and raw-curve review.

Read-only inputs. Fake data is refused unless explicitly requested and is never
reported as hardware validation. Does not change controller or trial parameters.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from hac_parameter_campaign import summarize,digest
from analyze_runs import paired
from protocol import CTRL_IDS


def check_rows(g,c,configured,meta,limits):
    duration=configured['duration_s']
    result={}
    frames=[]
    for kind,frame in [('G',g),('C',c)]:
        frame=frame.copy()
        frame['t']=frame.t_ms/1000-meta['device_t0_s']
        frame=frame[(frame.t>=0)&(frame.t<duration)]
        if len(frame)<2 or not np.isfinite(frame.select_dtypes(include='number').to_numpy()).all():
            raise RuntimeError(kind+' empty/nonfinite telemetry')
        gaps=np.diff(frame.t)
        if np.any(gaps<=0) or gaps.max()>2 or frame.t.iloc[0]>2 or frame.t.iloc[-1]<duration-2:
            raise RuntimeError(kind+' time coverage/gaps invalid')
        if not (frame['mode']==3).all():
            raise RuntimeError(kind+' unexpected mode during control window')
        if not frame.duty_cnt.between(0,500).all():
            raise RuntimeError(kind+' PWM outside the unchanged 5% power range')
        if not frame.vbat_mV.between(limits['min_vbat']*1000,limits['max_vbat']*1000,inclusive='neither').all():
            raise RuntimeError(kind+' supply outside plan bounds')
        result[kind+'_max_gap_s']=float(gaps.max())
        frames.append(frame)
    g,c=frames
    if (g.fan_pm!=0).any() or (g.faults!=0).any():
        raise RuntimeError('fan/fault observed during control window')
    if ((23+g.traw/8)>=limits['max_temp_c']).any() or (g.mcu_mC>=limits['max_mcu_c']*1000).any():
        raise RuntimeError('temperature outside plan bounds')
    if not (c.ctrl==CTRL_IDS[configured['ctrl']]).all() or not (c.ff==0).all():
        raise RuntimeError('controller/FF mismatch')
    if not (c.sp_mK==round(configured['sp']*1000)).all():
        raise RuntimeError('measured setpoint differs from plan')
    if not c.u_ppm.between(0,1000000).all():
        raise RuntimeError('controller output outside normalized range')
    if not (np.diff(c.seq)==1).all():
        raise RuntimeError('missing or duplicate controller sample sequence')
    pwm_error=np.abs(c.duty_cnt-c.u_ppm/2000)
    if pwm_error.max()>1:
        raise RuntimeError('actual PWM disagrees with unboosted FF-off control output')
    result['max_PWM_rounding_error_count']=float(pwm_error.max())
    result['vbat_min_V']=float(g.vbat_mV.min()/1000)
    result['vbat_max_V']=float(g.vbat_mV.max()/1000)
    steady=c[c.t>=duration-300]
    result['PWM_TV_count_per_min']=float(np.abs(np.diff(steady.duty_cnt)).sum()/5)
    return result,c


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--campaign',type=Path,required=True)
    ap.add_argument('--session',type=Path,required=True)
    ap.add_argument('--stage',choices=['pilot','validation'],required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--allow-fake',action='store_true',help='software test only; outputs conspicuously labeled fake')
    args=ap.parse_args()
    campaign,session=args.campaign.resolve(),args.session.resolve()
    for path,sha in json.loads((campaign/'source_hashes.json').read_text()).items():
        if digest(path)!=sha:
            raise RuntimeError('frozen campaign input changed '+path)
    info=json.loads((session/'session.json').read_text())
    if info.get('fake') is not True and info.get('fake') is not False:
        raise RuntimeError('explicit boolean fake/real session provenance is required')
    fake=info.get('fake') is True
    if fake and not args.allow_fake:
        raise RuntimeError('FAKE session cannot be used as hardware evidence')
    if not fake and info.get('transport')!='stlink':
        raise RuntimeError('expected actual ST-Link transport')
    plan_path=campaign/(args.stage+'_plan.json')
    plan=json.loads(plan_path.read_text())
    if info['plan']!=plan or info['provenance']['plan_sha256']!=digest(plan_path):
        raise RuntimeError('session plan differs from frozen prospective plan')
    if info['provenance']['elf_sha256']!=digest(ROOT/'firmware/build/imu_heater_rig.elf'):
        raise RuntimeError('session firmware provenance mismatch')
    shutdowns=sorted(session.glob('shutdown_*.json'))
    if not shutdowns:
        raise RuntimeError('session shutdown missing; do not inspect an unfinished session')
    shutdown=json.loads(shutdowns[-1].read_text())
    state=shutdown.get('state',{})
    if shutdown.get('verified_off') is not True or shutdown.get('errors') or any(state.get(k)!=0 for k in ['mode','duty_cnt','fan_pm','faults']):
        raise RuntimeError('clean heater/fan-off verification missing')
    metrics,excluded=summarize(session)
    if excluded or not metrics.precondition_met.all():
        raise RuntimeError('invalid/incomplete trials or unmet preconditions')
    traces={}
    extras=[]
    for row in metrics.itertuples():
        path=session/row.dir
        meta=json.loads((path/'meta.json').read_text())
        configured=next(r for r in plan['runs'] if r['id']==row.id)
        result,trace=check_rows(pd.read_csv(path/'G.csv'),pd.read_csv(path/'C.csv'),configured,meta,plan['host_limits'])
        extras.append({'dir':row.dir,**result})
        traces[(row.block,row.id)]=trace
    metrics=metrics.merge(pd.DataFrame(extras),on='dir',validate='one_to_one')
    args.out.mkdir(parents=True,exist_ok=False)
    metrics.to_csv(args.out/'reviewed_metrics.csv',index=False)
    label='FAKE SOFTWARE TEST ONLY' if fake else 'MEASURED HARDWARE SESSION'
    lines=[f'# {label}', '',f'Session: {session}',
           'All recorded trials passed timestamp, mode, controller, setpoint, FF, fan, PWM and precondition checks.',
           'A clean final heater/fan-off sample was recorded. This describes the recorded shutdown, not current live state.','']
    columns=['ss_rms_K','u_tv_per_min','PWM_TV_count_per_min','ready_s','overshoot_K','ss_mean_K']
    summary=metrics.groupby('id')[columns].agg(['mean','std','count'])
    summary.to_csv(args.out/'comparison_summary.csv')
    if plan['repeats']>=2:
        for reference in ['PI_original','FC_original']:
            lines.extend([paired(metrics,reference,cols=columns),''])
        lines.append('Paired intervals describe this small set of blocks; overlapping zero does not establish population superiority.')
    else:
        lines.append('Exploratory pilot has one block: no confidence interval or significance claim.')
    lines.extend(['','Ambient temperature was not independently recorded. Randomization and thermal preconditions do not prove ambient constancy.',
                  'The script does not complete the goal or decide whether the curve behavior is acceptable.',''])
    (args.out/'review.md').write_text('\n'.join(lines),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for block in sorted(metrics.block.unique()):
        fig,axes=plt.subplots(3,1,figsize=(12,8),layout='constrained')
        for identifier in [r['id'] for r in plan['runs']]:
            c=traces[(block,identifier)]
            axes[0].step(c.t,23+c.traw/8,where='post',label=identifier,linewidth=.8)
            late=c[c.t>=600]
            axes[1].step(late.t,23+late.traw/8,where='post',label=identifier,linewidth=.8)
            axes[2].step(c.t,c.duty_cnt/100,where='post',label=identifier,linewidth=.8)
        for ax in axes[:2]:
            ax.axhline(40,color='black',linewidth=.6)
            ax.axhspan(39.5,40.5,color='green',alpha=.08)
            ax.set_ylabel('Temperature (C)')
        axes[0].legend(fontsize=8,ncol=3)
        axes[2].set(xlabel='Device time since control start (s)',ylabel='Actual PWM duty (%)')
        for ax in axes:ax.grid(alpha=.2)
        fig.suptitle(f'{label} / {args.stage} / block {block}')
        fig.savefig(args.out/f'block_{block}_curves.png',dpi=140)
        plt.close(fig)
    sources=[Path(__file__),ROOT/'bench/hac_parameter_campaign.py',ROOT/'bench/analyze_runs.py',
             ROOT/'bench/data.py',ROOT/'bench/metrics.py',campaign/'source_hashes.json']
    inputs={str(p):digest(p) for p in sources}
    inputs.update({str(p):digest(p) for p in session.rglob('*') if p.is_file() and p.suffix in ['.csv','.json']})
    (args.out/'review_inputs.json').write_text(json.dumps(inputs,indent=2)+'\n')
    print(label, 'review complete:',args.out)


if __name__=='__main__':main()
