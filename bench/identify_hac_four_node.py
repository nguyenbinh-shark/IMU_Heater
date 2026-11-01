"""Offline development: passive heater/die/local-board/whole-board model.

Fit physical coefficients only on the original pulse and three E1 steps, using
both IMU and MCU temperature changes. Previously inspected staircases are
development checks, not independent validation. Does not access hardware.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.optimize import least_squares
from scipy.signal import lfilter

import identify_logs as ident

NAMES=['c_h','c_b','c_m','r_hi','r_ha','r_hb','r_bm','r_ma']


def matrices(q):
    ch,cb,cm=q['c_h'],q['c_b'],q['c_m'];ci=.05
    ghi,gha,ghb,gbm,gma=[1/q[n] for n in ['r_hi','r_ha','r_hb','r_bm','r_ma']]
    a=np.array([[-(ghi+gha+ghb)/ch,ghi/ch,ghb/ch,0.],
                [ghi/ci,-ghi/ci,0.,0.],
                [ghb/cb,0.,-(ghb+gbm)/cb,gbm/cb],
                [0.,0.,gbm/cm,-(gbm+gma)/cm]])
    return a,np.array([1/ch,0.,0.,0.])


def respond(q,ds,ambient,b0,m0):
    a,b=matrices(q);lam,vec=np.linalg.eig(a);lam,vec=lam.real,vec.real
    inv=np.linalg.inv(vec);ld=np.exp(lam*ident.DT)
    gain=np.expm1(lam*ident.DT)/lam*(inv@b)
    dev=ds.y[0]-ambient;initial=np.array([dev,dev,dev+b0,dev+m0])
    z0=inv@initial;k=np.arange(len(ds.p));out=np.zeros((2,len(k)))
    for i in range(4):
        z=ld[i]**k*z0[i]+lfilter([0.,gain[i]],[1.,-ld[i]],ds.p)
        out+=vec[[1,3],i,None]*z
    return out


def mcu_readings(folder,ds):
    session=ident.Session(ident.source_for(folder));session.poll()
    while session.behind():session.poll()
    tr=session.trace;t=tr.array('t');m=tr.array('mcu')
    valid=np.isfinite(m);t,m=t[valid],m[valid]
    if len(t)<20:raise ValueError('MCU data missing')
    size=max(1,int(2./np.median(np.diff(t))))
    m=uniform_filter1d(m,size=size,mode='nearest')
    origin=tr.ct[0] if session.source.kind=='run' else tr.array('t')[0]
    return np.interp(ds.tm+origin,t,m)


def prediction(q,delay,ds,ambient,b0,m0):
    values=respond(q,ds,ambient,b0,m0)
    return np.array([np.interp(ds.tm-delay,ds.g,row) for row in values])


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    root=ident.ROOT;session=root/'data/20261028_133922_E1_step_identification'
    folders=[root/'data/heat/20261022_195804']+[next(session.glob(f'{i:02d}_*/meta.json')).parent for i in range(3)]
    datasets=[ident.load(p,47.1) for p in folders]
    mcus=[mcu_readings(p,ds) for p,ds in zip(folders,datasets)]
    pre=[(ds.tm>=5)&(ds.tm<50) for ds in datasets]
    centers=[float(np.median(ds.y[k])) for ds,k in zip(datasets,pre)]
    bounds=[(np.log(1e-4),np.log(1e5))]*len(NAMES)+[(0.,4.)]
    for j,(ds,center) in enumerate(zip(datasets,centers)):
        bounds.extend([(center-.3,center+.3) if j else (ds.y.min()-30,ds.y.max()+30),(-15.,15.),(-15.,15.)])
    lo,hi=np.array(bounds).T

    def unpack(x):return dict(zip(NAMES,np.exp(x[:8]))),x[8],x[9:].reshape(-1,3)

    def residual(x):
        q,delay,offsets=unpack(x);errors=[]
        for ds,mcu,k,offset in zip(datasets,mcus,pre,offsets):
            predicted=prediction(q,delay,ds,*offset)
            errors.append(predicted[0]+offset[0]-ds.y)
            # Only the preheat baseline aligns the MCU channel. Weight 0.5 is
            # declared before viewing development predictions (ADC quantization).
            errors.append(.5*((predicted[1]-predicted[1,k].mean())-(mcu-mcu[k].mean())))
        return np.concatenate(errors)

    best=None;history=[]
    for slow in [1.,.2,5.]:
        guess=dict(c_h=.14,c_b=10.,c_m=100.*slow,r_hi=20.,r_ha=200.,r_hb=80.,r_bm=20.,r_ma=10.)
        x=[np.log(guess[n]) for n in NAMES]+[.3]
        for center in centers:x.extend([center,0.,0.])
        sol=least_squares(residual,x,bounds=(lo,hi),x_scale='jac',max_nfev=1800)
        row={'start':slow,'rss':float(sol.fun@sol.fun),'nfev':sol.nfev,'success':bool(sol.success)}
        history.append(row);print(json.dumps(row),flush=True)
        if best is None or sol.cost<best.cost:best=sol
    q,delay,offsets=unpack(best.x);a,b=matrices(q)
    training=[]
    for ds,mcu,k,offset in zip(datasets,mcus,pre,offsets):
        p=prediction(q,delay,ds,*offset)
        training.append({'name':ds.name,'ambient':float(offset[0]),'b0':float(offset[1]),'m0':float(offset[2]),
            'imu_rmse_K':float(np.sqrt(np.mean((p[0]+offset[0]-ds.y)**2))),
            'mcu_rmse_K':float(np.sqrt(np.mean(((p[1]-p[1,k].mean())-(mcu-mcu[k].mean()))**2)))})
    report={'status':'development_only','q':q,'delay_s':float(delay),'starts':history,'training':training,
            'time_constants_s':sorted((-1/np.linalg.eigvals(a)).real.tolist()),
            'heater_dc_gain_K_W':float(np.linalg.solve(a,-b)[1]),'mcu_weight':.5,
            'note':'Controller unchanged. All inspected staircases are development data; new prospective validation required.'}
    (args.out/'fit.json').write_text(json.dumps(report,indent=2))
    checks=[next(session.glob('03_*/meta.json')).parent]
    v=json.loads((root/'tmp/current_hac_model_validation.json').read_text())
    vstate=json.loads((Path(v['out'])/'state.json').read_text())
    if vstate.get('status')=='complete':checks.append(next(Path(vstate['session']).glob('*/meta.json')).parent)
    dev=[]
    for folder in checks:
        ds=ident.load(folder,47.1);mcu=mcu_readings(folder,ds);k=(ds.tm>=5)&(ds.tm<50)
        ambient=float(ds.y[k].mean());initial=ds.y.copy();initial[0]=ambient
        from dataclasses import replace
        prepared=replace(ds,y=initial);p=prediction(q,delay,prepared,ambient,0.,0.)
        e=p[0]+ambient-ds.y;heated=ds.tm>=60
        item={'name':ds.name,'imu_rmse_K':float(np.sqrt(np.mean(e[heated]**2))),
              'bias_K':float(e[heated].mean()),'mcu_rmse_K':float(np.sqrt(np.mean(((p[1]-p[1,k].mean())-(mcu-mcu[k].mean()))**2)))}
        dev.append(item);print('DEVELOPMENT',json.dumps(item),flush=True)
        np.savez(args.out/(folder.name+'_prediction.npz'),t=ds.tm,measured=ds.y,predicted=p[0]+ambient,mcu=mcu,predicted_mcu=p[1]+mcu[k].mean())
    report['development']=dev;report['finished_at']=dt.datetime.now().astimezone().isoformat()
    (args.out/'fit.json').write_text(json.dumps(report,indent=2))
    sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for f in folders for p in f.rglob('*') if p.is_file() and p.suffix in ('.csv','.json')}
    (args.out/'training_hashes.json').write_text(json.dumps(sources,indent=2))
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
