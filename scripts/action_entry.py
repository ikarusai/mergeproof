"""Composite Action shim. Inputs are data/env, never interpolated shell code."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(os.environ["MP_ACTION"])
sys.path.insert(0,str(root))
from mergeproof import cli
from mergeproof.core import load

out=Path(os.environ["MP_OUT"]) if os.environ["MP_OUT"] else Path(tempfile.mkdtemp(prefix="mergeproof-action-",dir=os.environ.get("RUNNER_TEMP")))
out.mkdir(parents=True,exist_ok=True)
if (out/"report.json").exists() or (out/"summary.md").exists():
    print("::error title=MergeProof::Use a fresh output directory; previous reports are not current evidence.")
    raise SystemExit(2)
fixtures=os.environ["MP_FIXTURES"] or str(root/"mergeproof/data/fixtures.json")
policy=os.environ["MP_POLICY"] or str(root/"mergeproof/data/policy.json")
common=["--fixtures",fixtures,"--policy",policy]
challenge=os.environ["MP_CHALLENGE"]
if not challenge:
    challenge=str(out/"challenge.json")
    code=cli.main(common+["challenge","--host",os.environ["MP_HOST"],"--out",challenge])
    if code:raise SystemExit(code)
else:
    if load(challenge).get("host") != os.environ["MP_HOST"]:
        print("::error title=MergeProof::Challenge host differs from action host.")
        raise SystemExit(2)
receipts=os.environ["MP_RECEIPTS"]
if not receipts:
    receipts=str(out/"empty-receipts.json");Path(receipts).write_text("[]")
code=cli.main(common+["check","--challenge",challenge,"--receipts",receipts,"--out",str(out),"--ledger",str(out/"used"),"--annotations"])
if (out/"summary.md").exists() and os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:f.write((out/"summary.md").read_text())
if os.environ.get("MP_BASE") and (out/"report.json").exists():
    diff=cli.main(["compare",os.environ["MP_BASE"],str(out/"report.json"),"--out",str(out/"comparison.json")])
    code=max(code,diff)
raise SystemExit(code)
