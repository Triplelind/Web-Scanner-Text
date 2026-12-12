"""Run each desktop smoke test in its own Python process."""

import os
from pathlib import Path
import subprocess
import sys


def main():
    runner = Path(__file__).resolve()
    directory = runner.parent
    root = directory.parent
    scripts = sorted(script for script in directory.glob("*_smoke.py") if script != runner)
    if not scripts:
        sys.exit("No desktop smoke tests were found.")
    env = dict(os.environ, PYTHONPATH=str(root))
    failures = []
    for script in scripts:
        print(f"Running {script.name}", flush=True)
        if subprocess.run([sys.executable, str(script)], cwd=root, env=env, check=False).returncode:
            failures.append(script.name)
    if failures:
        sys.exit("Desktop smoke failures: " + ", ".join(failures))
    print(f"Passed {len(scripts)} desktop smoke tests.")


if __name__ == "__main__":
    main()
