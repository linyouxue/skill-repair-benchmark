import numpy as np, glob, os
files=sorted(glob.glob('/root/data/*.npz'))
print('n_files',len(files))
fn=files[0]
print('sample',os.path.basename(fn))
d=np.load(fn,allow_pickle=True)
print('keys',list(d.keys()))
for k in d.keys():
    v=d[k]
    if hasattr(v,'shape'):
        print(k,'shape',v.shape,'dtype',v.dtype)
    else:
        print(k,type(v),v)
print('dt',d.get('dt'))
print('channels',d.get('channels'))
