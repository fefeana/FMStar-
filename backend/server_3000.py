"""Compatibility entry point for the canonical root FMStar server.

Render historically starts this path. Keep the wrapper tiny so the root
server_3000.py remains the single implementation and tests exercise the same code.
"""
from pathlib import Path
import runpy
import sys


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(project_root))
    runpy.run_path(str(project_root / "server_3000.py"), run_name="__main__")
