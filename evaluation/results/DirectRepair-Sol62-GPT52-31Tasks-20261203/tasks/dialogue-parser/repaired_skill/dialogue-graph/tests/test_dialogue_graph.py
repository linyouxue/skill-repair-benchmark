import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


PARSER = Path(__file__).resolve().parents[1] / "scripts" / "dialogue_graph.py"
sys.path.insert(0, str(PARSER.parent))
from dialogue_graph import Graph, parse_script


SCRIPT = '''\
[Gate]
Guard: Read this: "north -> east". -> Options

[Options]
1. [Observe] Look around. -> Gate
2. Say goodbye. -> LastLine
3. Leave. -> End
4. [Hurry] Leave quickly. -> End

[LastLine]
Guard: Farewell. -> End
'''


class DialogueGraphTests(unittest.TestCase):
    def test_graph_preserves_order_text_and_parallel_edges(self):
        data = parse_script(SCRIPT)
        self.assertEqual(data["nodes"], [
            {"id": "Gate", "speaker": "Guard", "text": 'Read this: "north -> east".', "type": "line"},
            {"id": "Options", "speaker": "", "text": "", "type": "choice"},
            {"id": "LastLine", "speaker": "Guard", "text": "Farewell.", "type": "line"},
        ])
        self.assertEqual(data["edges"], [
            {"from": "Gate", "to": "Options", "text": ""},
            {"from": "Options", "to": "Gate", "text": "1. [Observe] Look around."},
            {"from": "Options", "to": "LastLine", "text": "2. Say goodbye."},
            {"from": "Options", "to": "End", "text": "3. Leave."},
            {"from": "Options", "to": "End", "text": "4. [Hurry] Leave quickly."},
            {"from": "LastLine", "to": "End", "text": ""},
        ])
        self.assertEqual(Graph.from_dict(data).validate(), [])

    def test_explicit_end_is_preserved(self):
        data = parse_script(SCRIPT + "\n[End]\nNarrator: Fin.\n")
        self.assertEqual(data["nodes"][-1], {
            "id": "End", "speaker": "Narrator", "text": "Fin.", "type": "line",
        })
        self.assertEqual(Graph.from_dict(data).to_dot().count('"End" [label="End'), 1)

    def test_missing_target_and_unreachable_node(self):
        with self.assertRaisesRegex(ValueError, "Ghost.*not found"):
            parse_script(SCRIPT.replace("-> LastLine", "-> Ghost"))
        with self.assertRaisesRegex(ValueError, "Unreachable from 'Gate': Unused"):
            parse_script(SCRIPT + "\n[Unused]\nGuard: It is a dead end. -> Gate\n")

    def test_terminal_without_end_reference(self):
        data = parse_script("[A]\nGuide: See you later.\n")
        self.assertEqual(data["edges"], [])
        self.assertNotIn('"End"', Graph.from_dict(data).to_dot())

    def test_malformed_script(self):
        for script, message in [
            ("[A]\n[A]\n", "duplicate section"),
            ("[A]\nSpeaker: No target. ->\n", "missing target"),
            ("[A]\n1. No target.\n", "number. option text"),
            ("[A]\n1. Leave. -> End\nGuide: This is mixed.\n", "expected a new section"),
            ("[End]\nGuide: Leaving. -> End\n", "cannot have outgoing edges"),
        ]:
            with self.subTest(script=script), self.assertRaisesRegex(ValueError, message):
                parse_script(script)

    def test_dot_escapes_text_and_draws_the_shared_terminal_once(self):
        graph = Graph.from_dict(parse_script(SCRIPT))
        dot = graph.to_dot()
        self.assertIn(r'label="Gate\nGuard: Read this: \"north -> east\"."', dot)
        self.assertIn("shape=diamond", dot)
        self.assertIn("color=darkblue", dot)
        self.assertEqual(dot.count('  "End" [label="END"'), 1)
        self.assertEqual(dot.count(' -> "End"'), 3)
        if shutil.which("dot"):
            subprocess.run(["dot", "-Tsvg"], input=dot, text=True, capture_output=True, check=True)

    def test_deployed_solution_runs_without_skill_on_import_path(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            solution = base / "solution.py"
            source = base / "script.txt"
            json_output, dot_output = base / "dialogue.json", base / "dialogue.dot"
            shutil.copyfile(PARSER, solution)
            source.write_text(SCRIPT, encoding="utf-8")
            subprocess.run([
                sys.executable, str(solution), "--input", str(source),
                "--json", str(json_output), "--dot", str(dot_output),
            ], cwd=base, check=True)
            self.assertEqual(json.loads(json_output.read_text(encoding="utf-8")), parse_script(SCRIPT))
            self.assertTrue(dot_output.read_text(encoding="utf-8").startswith("digraph Dialogue {"))
