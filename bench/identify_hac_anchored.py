"""Development-only M3 fit anchored by the measured preheat E1 baseline.

The previously inspected staircase is development data, not a new holdout.
No controller or hardware writes. Raw logs and frozen identification stay intact.
R_ba is a declared coordinate choice for the unidentifiable thermal network,
not a measurement of board resistance or evidence for physical self-heating.
"""
import argparse
from dataclasses import asdict,replace
import datetime as dt
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.optimize import least_squares

import identify_logs as ident
from plant import ThermalPlant


def baseline(ds):
    selected=(ds.tm>=5)&(ds.tm<50)
    if selected.sum()<10:raise ValueError('insufficient preheat readings')
    return float(np.median(ds.y[selected]))


def fit(datasets, out, r_ba=10.0, width=.3):
    st=ident.STRUCTURES[-1]
    names=[n for n in st.names if n!='r_ba']
    anchored=['step_' in ds.name for ds in datasets]
    bounds=[(np.log(1e-4),np.log(1e5)) for n in names]+[(0.,4.)]
    centers=[]
    for ds,anchor in zip(datasets,anchored):
        center=baseline(ds);centers.append(center)
        bounds.extend([(center-width,center+width) if anchor else
                       (float(ds.y.min()-30),float(ds.y.max()+30)),(-15.,15.)])
    lower,upper=np.array(bounds).T

    def unpack(theta):
        q=dict(zip(names,np.exp(theta[:len(names)])));q['r_ba']=r_ba
        return q,theta[len(names)],theta[len(names)+1:].reshape(-1,2)

    def residual(theta):
        q,delay,offsets=unpack(theta)
        return np.concatenate([ident.predict(st,q,delay,ds,*offset)-ds.y
                               for ds,offset in zip(datasets,offsets)])

    best=None
    for slow in [1.,.2,5.]:
        guess=dict(st.guess);scale=47.1/ident.R_NOM
        for name in names:
            guess[name]*=scale if name.startswith('r_') else 1/scale
        guess['c_b']*=slow
        initial=[np.log(guess[n]) for n in names]+[.33]
        for center in centers:initial.extend([center,0.])
        sol=least_squares(residual,initial,bounds=(lower,upper),x_scale='jac',max_nfev=3000)
        print(json.dumps({'start':slow,'rss':float(sol.fun@sol.fun),'nfev':sol.nfev,
                          'success':bool(sol.success)}),flush=True)
        if best is None or sol.cost<best.cost:best=sol
    q,delay,offsets=unpack(best.x)
    result=SimpleNamespace(st=st,q=q,delay=delay)
    train=[]
    for ds,offset,anchor,center in zip(datasets,offsets,anchored,centers):
        yhat=ident.predict(st,q,delay,ds,*offset)
        train.append({'name':ds.name,'anchored':anchor,'baseline_c':center,
                      'ambient_c':float(offset[0]),'b0_c':float(offset[1]),
                      'rmse_K':float(np.sqrt(np.mean((yhat-ds.y)**2)))})
    p=ident.plant_params(q,r_heater=47.1)
    a,b=ThermalPlant(p)._matrices(1.)
    self_gain=float(np.linalg.solve(a,-b[:,1])[1])
    effective=float(np.median([offset[0] for offset,anchor in zip(offsets,anchored) if anchor]))
    p=replace(p,p_self=(effective-26.)/self_gain)
    report={'status':'development_fit','q':q,'delay_s':float(delay),'train':train,
            'fixed_coordinate_r_ba':r_ba,'baseline_tolerance_K':width,
            'note':'R_ba fixed to resolve structural ambiguity; not a physical measurement. '
                   'Inspected staircase is development data; a new independent validation is required.'}
    (out/'fit.json').write_text(json.dumps(report,indent=2))
    (out/'identified_params.json').write_text(json.dumps({'params':asdict(p),'delay_s':float(delay),
        'room_c':26.,'k_fan':None,'status':'development_only','note':report['note']},indent=2))
    return result,report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    root=ident.ROOT;session=root/'data/20261028_133922_E1_step_identification'
    paths=[root/'data/heat/20261022_195804']+[next(session.glob(f'{i:02d}_*/meta.json')).parent for i in range(3)]
    sources={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
             for folder in paths for p in folder.rglob('*') if p.is_file() and p.suffix in ('.csv','.json')}
    (args.out/'inputs.json').write_text(json.dumps(sources,indent=2))
    datasets=[ident.load(p,47.1) for p in paths]
    model,report=fit(datasets,args.out)
    # The old staircase has already been inspected. It cannot remain a fresh
    # validation for this revised identification protocol.
    val=ident.load(next(session.glob('03_*/meta.json')).parent,47.1)
    offset=ident.fit_session_offsets(model,val)
    prediction=ident.predict(model.st,model.q,model.delay,val,*offset)
    report['development_staircase_rmse_K']=float(np.sqrt(np.mean((prediction-val.y)**2)))
    report['development_staircase_offsets']=list(map(float,offset))
    report['finished_at']=dt.datetime.now().astimezone().isoformat()
    (args.out/'fit.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
