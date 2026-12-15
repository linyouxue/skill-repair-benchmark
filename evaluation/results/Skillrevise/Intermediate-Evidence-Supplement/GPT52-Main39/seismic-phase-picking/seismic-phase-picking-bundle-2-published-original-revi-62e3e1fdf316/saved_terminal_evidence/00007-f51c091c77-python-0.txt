import numpy as np, glob, os
mx=[]
for fn in glob.glob('/root/data/*.npz'):
    d=np.load(fn,allow_pickle=True)
    x=d['data']
    mx.append((float(np.max(np.abs(x))), os.path.basename(fn)))
mx.sort(reverse=True)
print('top10 by max abs amp')
for a,f in mx[:10]:
    print(a,f)
