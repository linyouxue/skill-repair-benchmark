import json
answers = {
  "q1_answer": 75753182516.0,
  "q2_answer": 2451,
  "q3_answer": ["037833100","025816109","166764100","674599105","H1467J104"],
  "q4_answer": ["VANGUARD GROUP INC","BlackRock, Inc.","STATE STREET CORP"],
}
path='/root/answers.json'
with open(path,'w') as f:
    json.dump(answers,f,indent=4)
print('wrote', path)

# validate
with open(path) as f:
    loaded=json.load(f)
assert set(loaded.keys())=={'q1_answer','q2_answer','q3_answer','q4_answer'}
assert isinstance(loaded['q1_answer'], (int,float))
assert isinstance(loaded['q2_answer'], (int,float))
assert isinstance(loaded['q3_answer'], list) and len(loaded['q3_answer'])==5 and all(isinstance(x,str) for x in loaded['q3_answer'])
assert isinstance(loaded['q4_answer'], list) and len(loaded['q4_answer'])==3 and all(isinstance(x,str) for x in loaded['q4_answer'])
print('validated OK')
