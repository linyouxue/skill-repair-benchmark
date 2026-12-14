import json
with open('report.json') as f:
    r=json.load(f)
print(r['impact_analysis'])
print('base binding lines',len(r['base_case']['binding_lines']),'cf binding lines',len(r['counterfactual']['binding_lines']))
print('first base lmp',r['base_case']['lmp_by_bus'][0])
