"""Resume only unmeasured E1 steps after a documented idle-reference shift.

The original plan/session are preserved. A long no-heat stabilization precedes
run_plan's fresh resume reference. State exposes the real child process owner.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from hac_parameter_campaign import summarize


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--session',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--stop-at',required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    plan=ROOT/'bench/plans/E1_step_identification.json'
    info=json.loads((args.session/'session.json').read_text())
    if hashlib.sha256(plan.read_bytes()).hexdigest()!=info['provenance']['plan_sha256']:
        raise RuntimeError('E1 plan differs from frozen session')
    def state(status,**details):
        payload={'status':status,'host_time':dt.datetime.now().astimezone().isoformat(),
                 'pid':os.getpid(),'stop_at':args.stop_at,'session':str(args.session),**details}
        temporary=args.out/'state.tmp';temporary.write_text(json.dumps(payload,indent=2));temporary.replace(args.out/'state.json')
        print(json.dumps(payload),flush=True)
    def child(cmd,stage):
        path=args.out/(stage+'.log')
        with path.open('w',encoding='utf-8') as stream:
            process=subprocess.Popen(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            state('running',stage=stage,runner_pid=process.pid,log=str(path))
            code=process.wait()
        text=path.read_text(encoding='utf-8',errors='replace')
        off=[json.loads(s.removeprefix('FINAL_OFF ')) for s in text.splitlines() if s.startswith('FINAL_OFF ')]
        if code or not off or not off[-1].get('verified_off'):
            raise RuntimeError(f'{stage} failed or off verification missing, exit={code}')
        return text
    try:
        text=child([sys.executable,'-X','utf8','-u',str(ROOT/'bench/wait_rest.py'),
                    '--stlink','--window','1200','--slope','.01','--max-wait','10800',
                    '--log',str(args.out/'stable_idle.csv')],'stable_idle')
        if not any(line.startswith('flat:') for line in text.splitlines()):
            raise RuntimeError('strict idle stabilization did not pass')
        text=child([sys.executable,'-X','utf8','-u',str(ROOT/'bench/run_plan.py'),str(plan),
                   '--stlink','--room','26','--yes','--resume',str(args.session),'--start','2',
                   '--stop-at',args.stop_at,'--resume-reason',
                   '2026-10-28: powered idle fell below original reference band (31.5-31.75 C vs 32.526 C). '
                   'Old runner stopped while IDLE/PWM0/FAN0 and independently verified off. '
                   'No third run had begun. Resume after 1200 s stable idle with fresh reference; '
                   'same plan, firmware and room setpoint 26 C; preserve all earlier measurements.'],
                   'resume_E1')
        if any(word in text for word in ['Stopping','Traceback','Interrupted','Scheduled deadline reached']):
            raise RuntimeError('E1 resume did not finish cleanly')
        metrics,excluded=summarize(args.session)
        metrics.to_csv(args.out/'E1_completed_metrics.csv',index=False)
        state('complete',verified_off=True,excluded=excluded)
    except Exception as exc:
        state('failed',error=repr(exc))
        raise


if __name__=='__main__':main()
