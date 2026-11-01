"""Tune only the deployed HAC's nine SQM parameters, with noisy PWM simulation.

Original parameters and firmware are never overwritten. Use a new output folder.
PC kernel links the exact deployed controllers.c; no extra controller gains.
"""
import argparse
import ctypes
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'sim'),str(ROOT/'bench')]
from plant import ThermalPlant, load_plant, perturb
from controllers import HACPurePI4H
from protocol import CTRL_IDS

METRICS=['ss_rms_K','u_tv_per_min','ready_s','overshoot_K','true_rms_K','ss_mean_K','energy_Wh']
FROZEN=ROOT/'sim/results/pure_pi4h_fc/tuned_params.json'
PLANT=ROOT/'data/identified/20261022_231653/identified_params.json'
DP=ctypes.POINTER(ctypes.c_double)
FP=ctypes.POINTER(ctypes.c_float)
BP=ctypes.POINTER(ctypes.c_ubyte)


def build(out):
    dll=out/'hac_kernel.dll'
    subprocess.run(['gcc','-O3','-shared','-static-libgcc','-ffp-contract=off','-I',str(ROOT/'firmware/App'),
                    str(ROOT/'firmware/App/controllers.c'),str(ROOT/'bench/hac_tuning_kernel.c'),
                    '-o',str(dll),'-lm'],check=True)
    lib=ctypes.CDLL(str(dll.resolve()))
    lib.hc_sim.argtypes=[ctypes.c_int,FP,ctypes.c_int,ctypes.c_int,DP,DP,DP,BP,DP,
                        ctypes.c_double,ctypes.c_double,ctypes.c_double,ctypes.c_int,DP,DP]
    lib.hc_sim.restype=ctypes.c_int
    lib.hc_ctrl_size.restype=ctypes.c_size_t
    lib.ctrl_configure.argtypes=[ctypes.c_void_p,ctypes.c_int,FP,ctypes.c_int]
    lib.ctrl_reset.argtypes=[ctypes.c_void_p,ctypes.c_float]
    lib.ctrl_update.argtypes=[ctypes.c_void_p,ctypes.c_float,ctypes.c_int]
    lib.ctrl_update.restype=ctypes.c_float
    return lib


def case(p,seed,noise,ambient=26.,cold=False,voltage=24.,phase=0.,uncertainty=0.):
    rng=np.random.default_rng(seed)
    if uncertainty:p=perturb(p,rng,uncertainty)
    plant=ThermalPlant(p)
    ab=[]
    for air in [1.,2.5]:
        ad,bd=plant._discrete(air,.32)
        ab.extend(ad.ravel()); ab.extend(bd.ravel())
    n=round(900/.32); ts=np.arange(n)*.32
    fresh=np.zeros(n,dtype=np.uint8); next_t=phase
    for k,t in enumerate(ts):
        if t+1e-9>=next_t:
            fresh[k]=1
            next_t+=1.28
    eps=np.zeros(n); eps[fresh.astype(bool)]=rng.normal(0,noise,int(fresh.sum()))
    x=np.full(3,ambient) if cold else plant.steady_state(0,ambient)
    env=np.c_[np.full(n,ambient),np.full(n,voltage),np.zeros(n)]
    return dict(name=f's{seed}_n{noise}_a{ambient}_v{voltage}_{"cold" if cold else "hot"}',
                p=p,ab=np.ascontiguousarray(ab,dtype=float),env=np.ascontiguousarray(env),
                noise=np.ascontiguousarray(eps),fresh=fresh,initial=np.ascontiguousarray(x),
                sigma=noise,seed=seed,cold=cold)


def colored_noise(c,rho,seed,room_amplitude=0.):
    """Exploratory disturbance model; it does not modify the controller."""
    fresh=c['fresh'].astype(bool)
    rng=np.random.default_rng(seed)
    eps=rng.normal(0,c['sigma'],int(fresh.sum()))
    for k in range(1,len(eps)):
        eps[k]=rho*eps[k-1]+np.sqrt(1-rho*rho)*eps[k]
    c['noise'][fresh]=eps
    if room_amplitude:
        c['env'][:,0]+=room_amplitude*np.sin(2*np.pi*np.arange(len(fresh))*.32/180.)
    c['rho']=rho
    return c


def run(lib,c,kind,vector,trace=False):
    vec=np.ascontiguousarray(vector,dtype=np.float32)
    out=np.zeros(7); tr=np.zeros((len(c['fresh']),4)) if trace else None
    p=c['p']
    code=lib.hc_sim(CTRL_IDS[kind],vec.ctypes.data_as(FP),len(vec),len(c['fresh']),
                    c['ab'].ctypes.data_as(DP),c['env'].ctypes.data_as(DP),
                    c['noise'].ctypes.data_as(DP),c['fresh'].ctypes.data_as(BP),
                    c['initial'].ctypes.data_as(DP),p.p_self,p.r_heater,p.sensor_delay,1,
                    out.ctypes.data_as(DP),tr.ctypes.data_as(DP) if trace else None)
    if code:raise RuntimeError(f'kernel failed {code}: {c["name"]}')
    return out,tr


def verify(lib,p,tuned):
    """Compare native driver to a Python loop calling the same C controller."""
    for name in ['PI','HACpurePI4H','FuzzypurePI4H','HACpure']:
        c=case(p,19,.06)
        vector=tuned['controllers'][name]['params']
        _,native=run(lib,c,name,vector,True)
        buf=ctypes.create_string_buffer(lib.hc_ctrl_size())
        arr=(ctypes.c_float*len(vector))(*vector)
        assert lib.ctrl_configure(buf,CTRL_IDS[name],arr,len(vector))==0
        lib.ctrl_reset(buf,40.)
        x=c['initial'].copy(); hist=[x[1]]*32; y=x[1]; u=0.; py=[]
        li=int(p.sensor_delay/.32); lw=p.sensor_delay/.32-li
        a=c['ab'][:9].reshape(3,3); b=c['ab'][9:18].reshape(3,3)
        for k in range(len(native)):
            hist[k%32]=x[1]
            if c['fresh'][k]:
                sensed=(1-lw)*hist[(k-li)%32]+lw*hist[(k-li-1)%32]+c['noise'][k]
                y=round(sensed/.125)*.125
                u=lib.ctrl_update(buf,y,1)
            duty=np.floor(u*.05*10000+.5)/10000
            py.append([x[1],y,u,duty])
            x=a@x+b@np.array([duty*24**2/p.r_heater,p.p_self,26.])
        difference=np.max(np.abs(native-np.array(py)))
        assert difference<1e-9,(name,difference)
    print('PASS native driver == independent Python loop for all 4 controllers',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--maxiter',type=int,default=100)
    ap.add_argument('--population',type=int,default=48)
    ap.add_argument('--seeds',type=int,nargs='+',default=[1,2,3])
    ap.add_argument('--stable-v2',action='store_true',
                    help='expanded cold/hot and delay training, stronger overshoot penalty')
    ap.add_argument('--plant',type=Path,default=PLANT)
    ap.add_argument('--colored-v3',action='store_true',
                    help='include weak/moderate correlated noise and slow room movement')
    ap.add_argument('--rms-priority',action='store_true',
                    help='prioritize RMS with an activity constraint, not excessive command smoothing')
    ap.add_argument('--holdout-seed-base',type=int,
                    help='fresh holdout draws for a prospectively frozen final candidate')
    args=ap.parse_args(); args.out.mkdir(parents=True,exist_ok=False)
    frozen=json.loads(FROZEN.read_text()); p,_=load_plant(args.plant)
    lib=build(args.out); verify(lib,p,frozen)
    # Fixed training draws. Holdout draws are generated independently below.
    training=[]
    for i,sigma in enumerate([.0,.03,.06,.10]):
        for j in range(6 if args.stable_v2 else 3):
            model=replace(p,sensor_delay=[.0,p.sensor_delay,.6][j%3]) if args.stable_v2 else p
            c=case(model,(1000 if args.stable_v2 else 100)+i*10+j,sigma,
                                 ambient=[25.,26.,28.][j%3],cold=(j%2==0 if args.stable_v2 else j==0),
                                 voltage=[23.6,24.,24.2][j%3],phase=[0.,.1,.6][j%3],
                                 uncertainty=(.2 if args.stable_v2 else (0. if j==1 else .1)))
            if args.colored_v3:colored_noise(c,[0.,.15,.6][j%3],51000+i*10+j,.25)
            training.append(c)
    baseline={}; rows=[]
    for c in training:
        baseline[c['name']]={}
        for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure']:
            value,_=run(lib,c,name,frozen['controllers'][name]['params'])
            baseline[c['name']][name]=value
            rows.append(dict(case=c['name'],id=name,split='train',**dict(zip(METRICS,value))))
    pd.DataFrame(rows).to_csv(args.out/'baseline_train.csv',index=False)
    evaluation=0; start=time.time()
    def objective(vector):
        nonlocal evaluation
        evaluation+=1
        costs=[]
        for c in training:
            m,_=run(lib,c,'HACpurePI4H',vector)
            ref=baseline[c['name']]['PI']
            rms=m[0]/max(ref[0],.01 if args.colored_v3 and c['sigma']>=.03 else .04)
            activity=m[1]/max(ref[1],.08)
            value=rms+.15*activity+.05*m[2]/80+.1*max(m[3]-.375,0)
            if args.rms_priority:
                value=rms+.02*activity+.03*m[2]/80+.75*max(activity-.8,0)
            if args.stable_v2:value+=.5*max(m[3]-.25,0)+2*max(m[3]-.5,0)
            if c['sigma']>=.03:value+=(4 if args.rms_priority else 2)*max(rms-1,0)+.25*max(activity-1,0)
            costs.append(value)
        return float(np.mean(costs)+.1*max(costs))
    candidates=[]
    original=np.array(frozen['controllers']['HACpurePI4H']['params'])
    for seed in args.seeds:
        rng=np.random.default_rng(seed)
        init=rng.uniform(.02,.98,(args.population,9)); init[0]=original
        generation=0
        def callback(x,convergence):
            nonlocal generation
            generation+=1
            if generation%10==0:
                payload={'seed':seed,'generation':generation,'evaluations':evaluation,
                         'elapsed_s':round(time.time()-start,1),'params':x.tolist()}
                (args.out/'progress.json').write_text(json.dumps(payload,indent=2))
                print(json.dumps(payload),flush=True)
        result=differential_evolution(objective,HACPurePI4H.bounds,init=init,seed=seed,
                    maxiter=args.maxiter,polish=False,tol=0,atol=0,callback=callback)
        candidate=dict(seed=seed,cost=float(result.fun),params=result.x.tolist(),evals=result.nfev)
        candidates.append(candidate)
        (args.out/'candidates.json').write_text(json.dumps(candidates,indent=2))
        print('CANDIDATE',json.dumps(candidate),flush=True)
    winner=min(candidates,key=lambda x:x['cost'])
    # Freeze winner BEFORE opening holdout outcomes; never select on holdout.
    tuned={'meta':{'origin':'parameter-only robust HAC tuning; candidate, not hardware validated',
            'controller_structure':'unchanged firmware CTRL 10, nine SQM parameters only',
            'frozen_source_sha256':hashlib.sha256(FROZEN.read_bytes()).hexdigest(),
            'plant_source':str(args.plant.resolve()),
            'plant_sha256':hashlib.sha256(args.plant.read_bytes()).hexdigest(),
            'kernel_verified':True,'training_seeds':[c['seed'] for c in training],
            'sensor_start':'no controller update before first scheduled sensor refresh after MODE CTRL',
            'selection':'minimum training objective across DE seeds; winner frozen before holdout',
            'de_candidates':candidates},'controllers':{'HACpurePI4H':winner}}
    tuned['meta']['stable_v2']=args.stable_v2
    tuned['meta']['colored_v3']=args.colored_v3
    tuned['meta']['rms_priority']=args.rms_priority
    holdout_base=args.holdout_seed_base if args.holdout_seed_base is not None else (19000 if args.stable_v2 else 9000)
    tuned['meta']['holdout_seed_base']=holdout_base
    tuned['meta']['disturbance_model']='training rho=0,0.15,0.6; room sinusoid +/-0.25 K, 180 s; not a measured sensor-noise calibration' if args.colored_v3 else 'independent Gaussian measurement noise'
    tuned['meta']['prior_exploration']='v1 rejected for excessive cold-start overshoot; this is a separate candidate and holdout' if args.stable_v2 else None
    (args.out/'candidate_params.json').write_text(json.dumps(tuned,indent=2))
    holdout=[]
    for i in range(32 if args.stable_v2 else 24):
        sigma=[.0,.03,.06,.10][i%4]
        model=replace(p,sensor_delay=[.1,.4,.62][i%3]) if args.stable_v2 else p
        c=case(model,holdout_base+i,sigma,
                            ambient=[24.,26.,29.][i%3],cold=(i//4)%2==0 if args.stable_v2 else i%4==0,
                            voltage=[23.5,24.,24.3][i%3],phase=[.0,.3,.7][i%3],uncertainty=.2)
        if args.colored_v3:colored_noise(c,[0.,.3,.75][i%3],holdout_base+42000+i,.25)
        holdout.append(c)
    all_rows=[]
    for split,cases in [('train',training),('holdout',holdout)]:
        for c in cases:
            for name in ['PI','FuzzypurePI4H','HACpurePI4H','HACpure','HAC_candidate']:
                kind='HACpurePI4H' if name=='HAC_candidate' else name
                vector=winner['params'] if name=='HAC_candidate' else frozen['controllers'][name]['params']
                value,_=run(lib,c,kind,vector)
                all_rows.append(dict(case=c['name'],id=name,split=split,noise_K=c['sigma'],
                                     **dict(zip(METRICS,value))))
    df=pd.DataFrame(all_rows); df.to_csv(args.out/'validation.csv',index=False)
    print(df.groupby(['split','id'])[METRICS[:5]].mean().to_string(),flush=True)
    (args.out/'status.json').write_text(json.dumps({'status':'offline_complete','evaluations':evaluation,
                    'elapsed_s':time.time()-start,'winner':winner,'hardware_validated':False},indent=2))


if __name__=='__main__':main()
