"""Complete MM-specific pilot metadata and freeze it before any hardware run."""
import hashlib
import json
from pathlib import Path
import sys
import datetime as dt

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[1]
out=root/'data/hac_direct_MM_pilot_20261029'
development=root/'data/hac_multimodel_tune_20261029_085237'
raw=pd.read_csv(development/'simulation.csv')
held=raw[raw.split=='holdout']
candidate=held[held.id=='candidate']
max_cold=float(candidate[candidate.cold].overshoot_K.max())
protocol_file=out/'protocol.json'
protocol=json.loads(protocol_file.read_text())
protocol['cold_start_limit']=f'MM fresh simulation holdout max cold overshoot {max_cold:.3f} K; model uncertainty remains, no hardware cold-start claim'
protocol['candidate_selection']='Winner chosen by declared multi-model training loss before holdout; direct pilot eligibility passed; prioritize reduced worst-case overshoot over V4 command smoothness'
protocol['alternative_preparation']='data/hac_direct_pilot_20261029 retains original V4 candidate, plans, hashes and review'
protocol['metadata_review']='Replaced V4-specific cold-start note during MM preparation; trial parameters, plans and gates unchanged; no hardware has started'
protocol_file.write_text(json.dumps(protocol,indent=2)+'\n')

avg=held.groupby(['model','cold','id']).mean(numeric_only=True)
names=['PI','FuzzypurePI4H','HACpurePI4H','HACpure','V4','candidate']
labels=['PI','FC','HAC delta-u old','HAC-u','HAC V4','HAC MM']
fig,axes=plt.subplots(1,2,figsize=(12,4.7),layout='constrained')
x=np.arange(len(names))
for model in [0,1]:
    axes[0].bar(x+(model-.5)*.36,[avg.loc[(model,False,n),'ss_rms_K']*1000 for n in names],width=.36,label=f'Model {model}')
    axes[1].bar(x+(model-.5)*.36,[held[(held.model==model)&held.cold&(held.id==n)].overshoot_K.max() for n in names],width=.36,label=f'Model {model}')
for ax in axes:
    ax.set_xticks(x,labels,rotation=20);ax.grid(axis='y',alpha=.2);ax.legend()
axes[0].set(title='Warm-board temperature RMS',ylabel='mK')
axes[1].set(title='Worst cold-start overshoot',ylabel='K')
fig.suptitle('Fresh simulation holdout only; thermal models unvalidated; no new hardware result',fontsize=12)
fig.savefig(out/'offline_MM_review.png',dpi=150)

lines=['# HAC MM candidate: offline preparation complete','',
       'These are simulations on two exploratory thermal models. No new parameters have run on hardware.',
       'The previous prospective plant-validation gate remains failed. This is a separate direct parameter pilot.','',
       '| Model | Start | Controller | RMS (mK) | Command TV/min | Ready mean (s) | Maximum overshoot (K) |',
       '|---|---|---|---:|---:|---:|---:|']
for model in [0,1]:
    for cold in [False,True]:
        for name,label in zip(['PI','V4','candidate'],['PI','HAC V4','HAC MM']):
            row=avg.loc[(model,cold,name)]
            maximum=held[(held.model==model)&(held.cold==cold)&(held.id==name)].overshoot_K.max()
            lines.append(f'| {model} | {"cold" if cold else "warm"} | {label} | {row.ss_rms_K*1000:.2f} | {row.u_tv_per_min:.5f} | {row.ready_s:.2f} | {maximum:.3f} |')
lines+=['','MM was selected by the training objective before this 96-case holdout was generated.',
        'MM reduces cold-start overshoot relative to V4. Warm-board RMS remains about 10% above PI; it is not proven superior.',
        'A separate native C/Python check passed with maximum output difference 3.10e-6, using wire-rounded parameters.',
        'Pilot: one randomized block containing HAC MM, original PI, FC, HAC-u and original HAC delta-u.',
        'A successful pilot must be reviewed before five independent comparison blocks; pilot data will not be pooled.',
        'Only nine SQM parameters change. Firmware, domains, labels, rules, rate estimator and accumulator remain unchanged.',
        'All fan commands, including cooldown, are zero in these new plans.',
        'User reconnects after 10:30. Fresh no-heat checks and flat rest are still required.',
        '', '[Review figure](offline_MM_review.png)','']
report=out/'offline_MM_review.md'
report.write_text('\n'.join(lines),encoding='utf-8')
manifest_file=out/'source_hashes.json'
manifest=json.loads(manifest_file.read_text())
for path in [protocol_file,development/'simulation.csv',development/'source_hashes.json',
             development/'state.json',Path(__file__),report,out/'offline_MM_review.png']:
    manifest[str(path.resolve())]=hashlib.sha256(path.read_bytes()).hexdigest()
manifest_file.write_text(json.dumps(manifest,indent=2)+'\n')
assert all(hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha for path,sha in manifest.items())
pointer={'status':'ready_offline','hardware_started':False,'out':str(out),
         'candidate':protocol['candidate'],'not_before':protocol['not_before'],
         'time':dt.datetime.now().astimezone().isoformat()}
(root/'tmp/current_hac_ready_pilot.json').write_text(json.dumps(pointer,indent=2)+'\n')
print(json.dumps(pointer))
