"""Record theoretical SQM constraints and exact wire values for pilot review."""
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'sim'))
from controllers import HACPurePI4H,hedge_semantics4
out=root/'data/hac_direct_MM_pilot_20261029'
protocol=json.loads((out/'protocol.json').read_text())
source=Path(protocol['candidate'])
params=json.loads(source.read_text())['params']
ctrl=HACPurePI4H(params)
output=hedge_semantics4(.5,*params[6:])
assert len(params)==9 and all(.02<=p<=.98 for p in params)
grids={'error':ctrl.s_e,'rate':ctrl.s_d,'output':output}
weights=[]
for i,name in enumerate(grids):
    a,rn,rp=params[3*i:3*i+3]
    mu={'L':a*rn,'P':a*(1-rn),'M':(1-a)*(1-rp),'V':(1-a)*rp}
    assert all(v>0 for v in mu.values()) and abs(sum(mu.values())-1)<1e-12
    assert np.all(np.diff(grids[name])>0)
    weights.append({'variable':name,**mu,'sum':sum(mu.values()),
                    'minimum_semantic_spacing':float(np.diff(grids[name]).min())})
pd.DataFrame(weights).to_csv(out/'hedge_weights.csv',index=False)
pd.DataFrame({'label_index':np.arange(11),'error_center_K':ctrl.s_e*20-5,
    'rate_center_K_s':ctrl.s_d*4-3,'increment_center_u':output*2-1}).to_csv(out/'semantic_centers.csv',index=False)
lines=['# MM HAC parameter card','',
       'Candidate only; not hardware validated. All nine values are rounded exactly as the CTRL command will send them.','',
       '`CTRL 10 '+' '.join(f'{p:.6f}' for p in params)+'`','',
       '| Variable | a | rho_n | rho_p | mu(L) | mu(P) | mu(M) | mu(V) | Sum |',
       '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for i,row in enumerate(weights):
    cells=[row['variable']]+[f'{v:.6f}' for v in params[3*i:3*i+3]]+[f'{row[k]:.6f}' for k in ['L','P','M','V','sum']]
    lines.append('| '+' | '.join(cells)+' |')
lines+=['','The existing four-hedge mapping uses mu(L)=a*rho_n, mu(P)=a*(1-rho_n),',
        'mu(M)=(1-a)*(1-rho_p), mu(V)=(1-a)*rho_p. All weights are positive and sum to one.',
        'All eleven semantic knots are strictly ordered in each variable.',
        'These checks establish admissible parameterization, not stability of the physical closed loop.','',
        'Unchanged: error domain [-5,15] K; rate domain [-3,1] K/s; increment domain [-1,1];',
        'theta_e=0.25, theta_d=0.75, theta_u=0.5; eleven labels; original 11x11 rule table;',
        'bilinear inference; four-sample rate estimator; accumulated/clamped output; 1.28 s controller period;',
        'firmware power normalization and 0.125 K sensor quantization.',
        'No added filter, deadband, multiplier, feedforward or boost. Baseline controller parameters remain frozen.','']
(out/'parameter_card.md').write_text('\n'.join(lines),encoding='utf-8')
print('\n'.join(lines))
