"""Parameter-only HAC surface design, independent of a fitted thermal model.

Match local velocity-PI sensitivity, using the frozen PI as a design reference.
This does NOT turn HAC into PI: the four-sample rate, nonlinear 11x11 surface,
fixed domains, accumulator and all firmware code remain unchanged. A fitted
surface is an experimental candidate, not evidence of closed-loop improvement.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'sim'), str(ROOT/'bench')]
from controllers import HACPurePI4H, T_CTRL


def evaluate(params, errors, rates):
    """Vectorized evaluation of the existing bilinear HAC surface."""
    ctrl = HACPurePI4H(params)
    xe = np.clip((errors+5)/20, ctrl.s_e[0], ctrl.s_e[-1])
    xd = np.clip((rates+3)/4, ctrl.s_d[0], ctrl.s_d[-1])
    i = np.clip(np.searchsorted(ctrl.s_e, xe)-1, 0, 9)
    j = np.clip(np.searchsorted(ctrl.s_d, xd)-1, 0, 9)
    a = (xe-ctrl.s_e[i])/(ctrl.s_e[i+1]-ctrl.s_e[i])
    b = (xd-ctrl.s_d[j])/(ctrl.s_d[j+1]-ctrl.s_d[j])
    s = ctrl.surface
    return 2*((1-a)*(1-b)*s[i,j]+a*(1-b)*s[i+1,j]
              +(1-a)*b*s[i,j+1]+a*b*s[i+1,j+1])-1


def local_grid():
    e, d = np.meshgrid(np.linspace(-.75,.75,25), np.linspace(-.12,.12,25))
    return e.ravel(), d.ravel()


def check_vectorization(params):
    rng = np.random.default_rng(9917)
    e, d = rng.uniform(-8,18,1000), rng.uniform(-4,2,1000)
    ctrl = HACPurePI4H(params)
    reference = [2*ctrl.infer(np.clip((x+5)/20,0,1), np.clip((y+3)/4,0,1))-1 for x,y in zip(e,d)]
    difference = float(np.max(np.abs(evaluate(params,e,d)-reference)))
    if difference > 1e-12:
        raise RuntimeError(f'vectorized surface mismatch {difference}')
    return difference


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--maxiter', type=int, default=250)
    ap.add_argument('--seeds', type=int, nargs='+', default=[61,62,63])
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = ROOT/'sim/results/pure_pi4h_fc/tuned_params.json'
    frozen = json.loads(source.read_text())
    old = frozen['controllers']['HACpurePI4H']['params']
    kp, ti = 10**np.array(frozen['controllers']['PI']['params'])
    ke, kd = kp*T_CTRL/ti, kp*T_CTRL
    # Continuous velocity PI gives these local coefficients per update.
    # Firmware PI evaluates its integral on the previous step, whereas HAC
    # uses a four-sample slope. Thus this is a sensitivity reference only.
    e, d = local_grid()
    target = ke*e+kd*d
    scale = max(float(np.sqrt(np.mean(target**2))), 1e-8)
    # Include larger excursions so local fitting does not leave start-up
    # completely unconstrained. This is a design grid, not a thermal model.
    ef, df = np.meshgrid(np.array([-5,-3,-1,0,1,3,5,8,12,15.]),
                         np.array([-.8,-.4,-.2,0,.1,.3,.6]))
    ef, df = ef.ravel(), df.ravel()
    far_target = np.clip(ke*ef+kd*df, -1, 1)
    far_scale = float(np.sqrt(np.mean(far_target**2)))
    def loss(p):
        near = np.mean(((evaluate(p,e,d)-target)/scale)**2)
        far = np.mean(((evaluate(p,ef,df)-far_target)/far_scale)**2)
        # Keep the primary objective explicit: small-error and rate sensitivity.
        return float(near+.15*far)
    candidates = []
    for seed in args.seeds:
        fit = differential_evolution(loss, HACPurePI4H.bounds, seed=seed,
                                     maxiter=args.maxiter, popsize=8, tol=1e-7, polish=True)
        row = {'seed':seed,'cost':float(fit.fun),'params':fit.x.tolist(),'nfev':fit.nfev}
        candidates.append(row)
        print(json.dumps(row),flush=True)
        (args.out/'candidates.json').write_text(json.dumps(candidates,indent=2))
    best = min(candidates, key=lambda x:x['cost'])
    wire = [float(f'{p:.6f}') for p in best['params']]
    ctrl = HACPurePI4H(wire)
    if not all(np.all(np.diff(g)>0) for g in [ctrl.s_e,ctrl.s_d]):
        raise RuntimeError('unordered semantic knots')
    checks = {label:check_vectorization(params) for label,params in [('original',old),('candidate',wire)]}
    probe_e, probe_d = np.meshgrid(np.arange(-4,5)*.125, np.arange(-4,5)*.009765625)
    probe_e, probe_d = probe_e.ravel(), probe_d.ravel()
    pd.DataFrame({'error_K':probe_e,'rate_K_s':probe_d,
        'original_du':evaluate(old,probe_e,probe_d),
        'candidate_du':evaluate(wire,probe_e,probe_d),
        'reference_du':ke*probe_e+kd*probe_d}).to_csv(args.out/'surface_probe.csv',index=False)
    files = [source,Path(__file__),ROOT/'sim/controllers.py',ROOT/'firmware/App/controllers.c',
             ROOT/'firmware/App/controllers.h',ROOT/'firmware/build/imu_heater_rig.elf']
    manifest = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    payload = {'controller':'HACpurePI4H','params':wire,'design':'local surface sensitivity matching',
        'target_error_coefficient':float(ke),'target_rate_coefficient':float(kd),
        'selection':'minimum declared geometry loss across seeds, before any new hardware data',
        'training_cost':best['cost'],'wire_cost':loss(wire),'vectorization_checks':checks,
        'hardware_validated':False,'thermal_model_validated':False,
        'limitations':'PI local velocity sensitivity is a design reference; different rate history and update timing remain. No claim of equivalent dynamics or improved measured temperature.',
        'source_sha256':manifest}
    (args.out/'candidate_wire_params.json').write_text(json.dumps(payload,indent=2)+'\n')
    print('CANDIDATE',json.dumps(payload),flush=True)


if __name__ == '__main__':
    main()
