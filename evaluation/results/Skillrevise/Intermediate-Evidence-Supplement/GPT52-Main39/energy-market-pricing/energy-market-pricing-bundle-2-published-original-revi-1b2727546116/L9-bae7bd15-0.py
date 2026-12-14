import json, numpy as np
from pathlib import Path

data=json.loads(Path('network.json').read_text())
branch=np.array(data['branch'],dtype=float)
status=branch[:,10]
rateA=branch[:,5]
rateB=branch[:,6]
rateC=branch[:,7]
for name,rate in [('RATE_A',rateA),('RATE_B',rateB),('RATE_C',rateC)]:
    inserv=rate[(status>0.5)]
    pos=inserv[inserv>0]
    print(name,'in-service count',len(inserv),'positive',len(pos),'pct',len(pos)/len(inserv))
    if len(pos):
        print('  min',pos.min(),'p5',np.percentile(pos,5),'p50',np.percentile(pos,50),'p95',np.percentile(pos,95),'max',pos.max())

# locate target line 64-1501
f=64;t=1501
mask=((branch[:,0]==f)&(branch[:,1]==t))|((branch[:,0]==t)&(branch[:,1]==f))
idx=np.where(mask)[0]
print('target line matches',idx.size)
if idx.size:
    for i in idx[:10]:
        print('idx',i,'row',branch[i,:13])
