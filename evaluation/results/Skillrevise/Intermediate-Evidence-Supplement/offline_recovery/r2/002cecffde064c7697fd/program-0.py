import json
r = json.load(open('report.json'))
print('Top-level keys:', list(r.keys()))
print('summary keys:', list(r['summary'].keys()))
print('summary:', json.dumps(r['summary'], indent=2))
print('n generators:', len(r['generators']), 'first:', r['generators'][0])
print('n buses:', len(r['buses']), 'first:', r['buses'][0])
print('most_loaded_branches count:', len(r['most_loaded_branches']))
for b in r['most_loaded_branches'][:5]: print(' ', b)
print('feasibility:', r['feasibility_check'])
# Sanity
s = r['summary']
bal = s['total_generation_MW'] - s['total_load_MW'] - s['total_losses_MW']
print('gen - load - losses =', bal, '(should be ≈ shunt P)')
