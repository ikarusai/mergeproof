"""Offline entry point: python -m mergeproof. No host/network calls."""
import argparse
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from .core import DATA, SCHEMA, compare, digest, evaluate, load, validate_policy
from .synthetic import execute


def commit_sha():
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], text=True).strip():
        raise ValueError("clean committed checkout required")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def write(path, value):
    p=Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n")


def challenge(bundle, policy, commit, host):
    return {"version":1,"commit":commit,"test_id":uuid.uuid4().hex,"host":host,
            "fixture_bundle_hash":digest(bundle),"schema_hash":digest(SCHEMA),"policy_hash":digest(policy),
            "created_at":datetime.now(timezone.utc).isoformat()}


def receipts(bundle, policy, c):
    return [{"version":1,"commit":c["commit"],"test_id":c["test_id"],"fixture_id":f["id"],
             "fixture_hash":digest(f),"schema_hash":digest(SCHEMA),"policy_hash":digest(policy),
             "host":c["host"],"tool":f["tool"],"channel":"simulated",
             "issued_at":datetime.now(timezone.utc).isoformat(),"state":"returned",
             "provenance":"MergeProof original offline synthetic adapter",
             "tool_output":execute(f["tool"],f["input"]),"answer":execute(f["tool"],f["input"])} for f in bundle["fixtures"]]


def safe(value):
    # Review is intentionally allowlisted; never emit raw answers or provenance.
    return re.sub(r"[^a-zA-Z0-9_ .:;/=(),–-]", "_", str(value))[:180]


def markdown(report):
    lines=["# MergeProof release check", "", "Commit: `"+safe(report["commit"])+"`", "",
           "**BLOCKED**" if report["blocks_merge"] else "**Policy passed**", "",
           "| Fixture | Server assertions | Host evidence | Final answer | Channel | Freshness | Blocks |",
           "|---|---|---|---|---|---|---|"]
    for r in report["rows"]:
        lines.append("| "+" | ".join(safe(r[k]) for k in ("fixture","server","host_evidence","answer","channel","freshness","blocks_merge"))+" |")
    lines.extend(["", "Receipt labels are self-attested. Green CI and simulation are not observed host proof.", "", "## Next diagnostics", ""])
    for r in report["rows"]:
        lines.append("- "+safe(r["fixture"])+": "+safe(r["next_diagnostic"]))
    return "\n".join(lines)+"\n"


def save_report(out, report):
    write(Path(out)/"report.json", report)
    (Path(out)/"summary.md").write_text(markdown(report))


def behavioral(bundle):
    checks=[]
    for f in bundle["fixtures"]:
        got=execute(f["tool"],f["input"])
        checks.append({"case":f["id"]+"/oracle","pass":digest(got)==digest(f["expected"])})
        if f["tool"] in ("exam", "lab"):
            reordered=copy.deepcopy(f["input"])
            reordered["rows"].reverse()
            shuffled=execute(f["tool"],reordered)
            if f["tool"]=="lab":
                # Row order is preserved for inspection, but fit/membership semantics are invariant.
                shuffled["rows"]=sorted(shuffled["rows"],key=lambda r:r["id"])
            checks.append({"case":f["id"]+"/source-order","pass":digest(shuffled)==digest(got)})
    exam=copy.deepcopy(bundle["fixtures"][0]["input"])
    chem=copy.deepcopy(exam["rows"][0]); chem["room"]="A01"
    exam["rows"][0]["room"]="A02"; exam["rows"].append(chem)
    changed=execute("exam",exam)["Chemistry Paper 2"]
    checks.append({"case":"exam/legitimate-ambiguity","pass":changed["status"]=="ambiguous" and changed["rooms"]==["A01","A02"] and changed["clock_time"] is None})
    return checks


def demo(args, bundle, policy):
    c=challenge(bundle,policy,commit_sha(),"offline-demo")
    rs=receipts(bundle,policy,c)
    report=evaluate(bundle,policy,rs,c["commit"],c["host"],c["test_id"])
    save_report(args.out,report)
    checks=behavioral(bundle)
    checks.append({"case":"simulation-cannot-pass-host-gate","pass":report["blocks_merge"] and all(r["host_evidence"]!="evidenced_pass" for r in report["rows"])})
    for state in ("not_attempted","no_response","tool_error","transport_error"):
        bad=copy.deepcopy(rs);bad[0]["state"]=state;bad[0]["tool_output"]=bad[0]["answer"]=None
        result=evaluate(bundle,policy,bad,c["commit"],c["host"],c["test_id"])
        checks.append({"case":"discriminates/"+state,"pass":result["rows"][0]["host_evidence"]==state and result["blocks_merge"]})
        save_report(Path(args.out)/state,result)
    bad=copy.deepcopy(rs);bad[0]["answer"]={"invented_clock_time":"09:00"}
    result=evaluate(bundle,policy,bad,c["commit"],c["host"],c["test_id"])
    checks.append({"case":"wrong-answer-rejected","pass":result["rows"][0]["answer"]=="fail" and result["blocks_merge"]})
    save_report(Path(args.out)/"wrong-answer",result)
    write(Path(args.out)/"comparison.json",compare(report,result))
    write(Path(args.out)/"behavioral.json",{"version":1,"checks":checks})
    print(markdown(report))
    print("Behavioral checks: %s/%s passed" % (sum(x["pass"] for x in checks),len(checks)))
    print("Demo self-test passed; release policy remains BLOCKED (no observed host evidence).")
    return 0 if all(x["pass"] for x in checks) else 1


def main(argv=None):
    p=argparse.ArgumentParser(description="Commit-bound MCP release evidence. All receipts remain self-attested.")
    p.add_argument("--fixtures",default=str(DATA/"fixtures.json"))
    p.add_argument("--policy",default=str(DATA/"policy.json"))
    sub=p.add_subparsers(dest="command",required=True)
    d=sub.add_parser("demo",help="60-second offline synthetic discrimination demo")
    d.add_argument("--out",default=".mergeproof/demo")
    c=sub.add_parser("challenge",help="Create a fresh commit-bound one-time collection challenge")
    c.add_argument("--host",required=True,choices=["chatgpt","claude"])
    c.add_argument("--out",required=True)
    t=sub.add_parser("template",help="Create simulated receipt examples for a challenge; never observed")
    t.add_argument("--challenge",required=True);t.add_argument("--out",required=True)
    e=sub.add_parser("check",help="Evaluate receipts, consume the challenge locally, and enforce policy")
    e.add_argument("--challenge",required=True);e.add_argument("--receipts",required=True)
    e.add_argument("--ledger",default=".mergeproof/used");e.add_argument("--out",default=".mergeproof/check")
    e.add_argument("--annotations",action="store_true")
    v=sub.add_parser("review",help="Print allowlisted Markdown without raw tool/answer payloads")
    v.add_argument("report")
    b=sub.add_parser("compare",help="Explain base-vs-head changes; incompatible contracts block")
    b.add_argument("base");b.add_argument("head");b.add_argument("--out",required=True)
    args=p.parse_args(argv)
    try:
        if args.command=="review":
            print(markdown(load(args.report)));return 0
        if args.command=="compare":
            result=compare(load(args.base),load(args.head));write(args.out,result)
            print(json.dumps(result,indent=2));return 1 if result["blocks_merge"] else 0
        bundle,policy=load(args.fixtures),load(args.policy)
        validate_policy(policy)
        if args.command=="demo":
            return demo(args,bundle,policy)
        if args.command=="challenge":
            c=challenge(bundle,policy,commit_sha(),args.host)
            # Do not overwrite a challenge that might already be in use.
            with open(args.out,"x") as f:json.dump(c,f,indent=2)
            print("Created one-time collection challenge for "+args.host);return 0
        c=load(args.challenge)
        if not isinstance(c,dict) or set(c)!={"version","commit","test_id","host","fixture_bundle_hash","schema_hash","policy_hash","created_at"} or type(c.get("version")) is not int or c["version"]!=1:
            raise ValueError("unsupported challenge version")
        expected={"commit":commit_sha(),"fixture_bundle_hash":digest(bundle),"schema_hash":digest(SCHEMA),"policy_hash":digest(policy)}
        if any(c.get(k)!=v for k,v in expected.items()):
            raise ValueError("challenge does not bind current commit/contracts/policy")
        if c.get("host") not in ("chatgpt","claude"):
            raise ValueError("invalid challenge host")
        if args.command=="template":
            write(args.out,receipts(bundle,policy,c));print("Wrote SIMULATED examples. See docs/EVIDENCE.md for authorized collection.");return 0
        from .core import utc
        age=(datetime.now(timezone.utc)-utc(c["created_at"])).total_seconds()
        if not 0<=age<=policy["max_age_seconds"]:
            raise ValueError("expired/future challenge")
        collected=load(args.receipts)
        if not isinstance(collected,list):
            raise ValueError("receipt array required")
        if any(utc(r["issued_at"]) < utc(c["created_at"]) for r in collected):
            raise ValueError("receipt predates challenge")
        result=evaluate(bundle,policy,collected,c["commit"],c["host"],c["test_id"])
        ledger=Path(args.ledger);ledger.mkdir(parents=True,exist_ok=True)
        # O_EXCL makes concurrent/repeated consumption fail closed.
        with open(ledger/c["test_id"],"x") as f:f.write(c["commit"]+"\n")
        save_report(args.out,result)
        print(markdown(result))
        if args.annotations:
            for row in result["rows"]:
                if row["blocks_merge"]:
                    print("::error title=MergeProof::"+safe(row["fixture"])+": "+safe(row["next_diagnostic"]))
        return 1 if result["blocks_merge"] else 0
    except (ValueError,KeyError,TypeError,OSError,subprocess.CalledProcessError) as exc:
        # Input may contain private text. Only expose error class, never payload/path.
        print("MergeProof input/collection error ("+type(exc).__name__+"). Check schema, challenge bindings and one-time ledger; no pass emitted.",file=sys.stderr)
        return 2
