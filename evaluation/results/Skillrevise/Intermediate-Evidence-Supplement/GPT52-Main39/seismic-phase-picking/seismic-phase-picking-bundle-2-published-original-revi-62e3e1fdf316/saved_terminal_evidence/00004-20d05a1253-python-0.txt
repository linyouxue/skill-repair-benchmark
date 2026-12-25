import seisbench.models as sbm
print('Model classes:', [c for c in dir(sbm) if c[0].isupper()][:30])
for cls_name in ['PhaseNet','EQTransformer','GPD','DPP','BasicPhaseAE']:
    if hasattr(sbm, cls_name):
        cls=getattr(sbm, cls_name)
        print('\n',cls_name,'pretrained:', getattr(cls,'list_pretrained',lambda:[])())
