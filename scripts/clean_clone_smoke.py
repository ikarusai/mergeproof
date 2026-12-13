"""Smoke the documented user entry point in a clean clone, without network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="mergeproof-clean-") as tmp:
    checkout=Path(tmp)/"repo"
    subprocess.run(["git","clone","--quiet","--no-local",str(source),str(checkout)],check=True)
    env=dict(os.environ)
    env.pop("PYTHONPATH",None)
    subprocess.run([sys.executable,"-m","mergeproof","demo","--out",str(Path(tmp)/"demo")],cwd=checkout,env=env,check=True)
    report=json.loads((Path(tmp)/"demo/report.json").read_text())
    assert report["blocks_merge"] and all(r["channel"]=="simulated" for r in report["rows"])
    subprocess.run([sys.executable,"-m","mergeproof","review",str(Path(tmp)/"demo/report.json")],cwd=checkout,env=env,check=True)
    print("Clean-clone user entry point smoke passed; host remains unverified.")
