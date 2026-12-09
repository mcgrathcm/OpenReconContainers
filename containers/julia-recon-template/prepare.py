from pathlib import Path
import runpy

prepare = runpy.run_path(str(Path(__file__).resolve().parents[2] / "runtime" / "prepare.py"))["prepare"]
prepare(Path(__file__).resolve().parent)
