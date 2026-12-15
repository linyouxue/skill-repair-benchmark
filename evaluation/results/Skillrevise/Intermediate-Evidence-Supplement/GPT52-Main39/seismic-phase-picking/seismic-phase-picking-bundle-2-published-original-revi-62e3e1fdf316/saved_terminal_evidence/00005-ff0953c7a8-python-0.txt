import seisbench.models as sbm
for name in ['stead','geofon','instance','original']:
    try:
        print('loading PhaseNet',name)
        m=sbm.PhaseNet.from_pretrained(name)
        print(' ok',m)
        break
    except Exception as e:
        print(' fail',e)
