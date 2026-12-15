import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('saved_terminal',Path(__file__).parents[1]/'scripts/extract_saved_terminal_evidence.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ExtractionTests(unittest.TestCase):
 def test_literal_printf_is_not_executed(self):
  x=m.literal_writes("printf '%s\\n' '$(touch /MUST_NOT_RUN)' 'b' > /root/out && cat /root/out")
  self.assertEqual(x[0][1],'$(touch /MUST_NOT_RUN)\nb\n')
 def test_quoted_heredoc(self):
  self.assertEqual(m.literal_writes("cat > /app/a << 'END'\n$HOME\nEND\n")[0][1],'$HOME\n')
  self.assertEqual(m.literal_writes('cat > /app/a << END\n$HOME\nEND\n'),[])
 def test_failed_observation_not_accepted(self):
  self.assertFalse(m.successful('Tool: terminal\nResult:\n[An error occurred]\nExit code: 0'))
 def test_display_removes_only_transport(self):
  result='Tool: terminal\nResult:\n\x1b[?2004lhello\n\x1b[?2004h\n\n📁 Working directory: /app\n✅ Exit code: 0'
  self.assertEqual(m.display(result),'hello\n')
 def test_program_source_inert(self):
  self.assertEqual(m.python_sources('python3 -c "print(123)"'),['print(123)'])
if __name__=='__main__':unittest.main()
