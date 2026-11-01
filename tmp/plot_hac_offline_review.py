from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'bench'))
from tune_hac_surface import evaluate

out=root/'data/hac_direct_pilot_20261029'
q=pd.read_csv(root/'data/hac_v4_qualification_20261029/exploratory_stress.csv')
avg=q[~q.cold].groupby(['model','id']).mean(numeric_only=True)
names=['PI','FuzzypurePI4H','HACpurePI4H','HACpure','candidate']
labels=['PI','FC','HAC delta-u old','HAC-u','HAC V4']
frozen=json.loads((root/'sim/results/pure_pi4h_fc/tuned_params.json').read_text())
old=frozen['controllers']['HACpurePI4H']['params']
new=json.loads((root/'data/hac_v4_rounded_20261029/candidate_wire_params.json').read_text())['params']
fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
for ax,metric,factor,title,unit in [
    (axes[0,0],'ss_rms_K',1000,'Warm-board temperature RMS','mK'),
    (axes[0,1],'u_tv_per_min',1,'Warm-board command variation','normalized u / min')]:
    x=np.arange(len(names))
    for model in [0,1]:
        ax.bar(x+(model-.5)*.36,[avg.loc[(model,n),metric]*factor for n in names],
               width=.36,label=f'Exploratory model {model}')
    ax.set_xticks(x,labels,rotation=15)
    ax.set_ylabel(unit);ax.set_title(title);ax.grid(axis='y',alpha=.2)
    ax.legend(fontsize=8)
errors=np.linspace(-1,1,401)
for label,params in [('Original',old),('V4 candidate',new)]:
    axes[1,0].plot(errors,evaluate(params,errors,np.zeros_like(errors)),label=label)
axes[1,0].set(xlabel='Error (K)',ylabel='Increment of u',title='Error correction at zero rate')
axes[1,0].legend();axes[1,0].grid(alpha=.2)
rates=np.linspace(-.06,.06,401)
for error in [-.25,.25]:
    for label,params,style in [('Original',old,'-'),('V4 candidate',new,'--')]:
        axes[1,1].plot(rates,evaluate(params,np.full_like(rates,error),rates),style,
                       label=f'{label}, error={error:+.2f} K')
axes[1,1].set(xlabel='Estimated error rate (K/s)',ylabel='Increment of u',title='Rate response near the setpoint')
axes[1,1].legend(fontsize=8);axes[1,1].grid(alpha=.2)
fig.suptitle('Offline development review only: thermal models unvalidated; no new hardware result',fontsize=12)
fig.savefig(out/'offline_review.png',dpi=150)
lines=['# Offline candidate review, 29 October 2026','',
       'No hardware has run with these new parameters. Both thermal models remain unvalidated.',
       'The failed model-validation campaign is preserved. These exploratory simulations qualify a direct parameter pilot only.','',
       '| Controller | Warm RMS model 0 (mK) | Warm RMS model 1 (mK) | Command TV/min model 0 | Command TV/min model 1 |',
       '|---|---:|---:|---:|---:|']
for n,label in zip(names,labels):
    lines.append(f'| {label} | {avg.loc[(0,n),"ss_rms_K"]*1000:.2f} | {avg.loc[(1,n),"ss_rms_K"]*1000:.2f} | {avg.loc[(0,n),"u_tv_per_min"]:.5f} | {avg.loc[(1,n),"u_tv_per_min"]:.5f} |')
lines+=['','Candidate V4 warm-start RMS is approximately 3–5% above PI, while command variation is approximately 92% lower.',
        'Cold-start overshoot reached 1.625 K. This remains unresolved; the prepared warm-board pilot cannot prove cold-start performance.',
        'The alternative local PI-sensitivity fit was rejected for approximately +0.14 K warm-board bias.',
        '', '[Review figure](offline_review.png)', '',
        'Frozen plans: pilot_plan.json (one block, five controllers), validation_plan.json (five fresh blocks, four controllers).',
        'Firmware and baseline parameters remain unchanged. New runtime parameters are nine original SQM values rounded to six decimals.',
        'No hardware work before the user reconnects after 10:30. Fresh smoke and flat-rest checks precede the pilot.',
        'A separate multi-model parameter optimization is investigating worst-case overshoot; it does not overwrite this candidate or these plans.','']
(out/'offline_review.md').write_text('\n'.join(lines),encoding='utf-8')
print(out/'offline_review.png')
