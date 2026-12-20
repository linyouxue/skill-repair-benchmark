"""Keep existing scoring scripts and the CLI pointed at the native verifier."""
import runpy
from pathlib import Path

_scorer = runpy.run_path(str(Path(__file__).resolve().parents[1] / "verifier/score.py"))
read = _scorer["read"]
integer = _scorer["integer"]
close = _scorer["close"]
miles = _scorer["miles"]
replay = _scorer["replay"]
grade = _scorer["grade"]
main = _scorer["main"]

if __name__ == "__main__":
    main()
