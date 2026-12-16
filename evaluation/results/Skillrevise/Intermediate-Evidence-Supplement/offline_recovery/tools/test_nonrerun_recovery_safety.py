import importlib.util,sys,unittest
from pathlib import Path
scripts=Path(__file__).parents[1]/'scripts';sys.path.insert(0,str(scripts))
spec=importlib.util.spec_from_file_location('sec_recovery',scripts/'recover_sec_original_outputs_without_execution.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class SafetyTests(unittest.TestCase):
 def test_only_reads(self):
  self.assertTrue(m.safe_read_command('ls -la /root/answers.json && cat /root/answers.json'))
  self.assertTrue(m.safe_read_command('cat /root/answers.json && echo && ls -ლა /root/answers.json'))
 def test_no_hidden_writes(self):
  self.assertFalse(m.safe_read_command('cat /root/answers.json > /tmp/copy'))
  self.assertFalse(m.safe_read_command('cat /root/answers.json; rm /root/answers.json'))
  self.assertFalse(m.safe_read_command('echo $(touch /tmp/x)'))
 def test_no_arbitrary_python(self):
  self.assertFalse(m.safe_read_command('python3 -c "open(\'/root/answers.json\',\'w\').write(\'x\')"'))
 def test_original_bad_ls_still_has_complete_json(self):
  x='Tool: terminal\nResult:\n{"q1_answer":1,"q2_answer":2,"q3_answer":[],"q4_answer":[]}\nls: invalid option\n\n📁 Working directory: /root\n❌ Exit code: 2'
  self.assertEqual(m.observed_json(x)[1]['q2_answer'],2)
 def test_partial_preview_not_recovered(self):
  x='Tool: terminal\nResult:\n{"q1_answer":1,"q2_answer":2\n\n📁 Working directory: /root\n✅ Exit code: 0'
  self.assertIsNone(m.observed_json(x))
if __name__=='__main__':unittest.main()
