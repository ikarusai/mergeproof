import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from mergeproof import cli
from mergeproof.core import DATA, SCHEMA, compare, digest, evaluate, load, validate_receipt, validate_policy
from mergeproof.synthetic import execute

SHA="a"*40


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.bundle=load(DATA/"fixtures.json")
        self.policy=load(DATA/"policy.json")
        self.c=cli.challenge(self.bundle,self.policy,SHA,"chatgpt")
        self.rs=cli.receipts(self.bundle,self.policy,self.c)

    def run_eval(self, rs=None, policy=None):
        return evaluate(self.bundle,policy or self.policy,self.rs if rs is None else rs,SHA,"chatgpt",self.c["test_id"])

    def claimed_observed(self):
        for r in self.rs:
            r["channel"]="observed";r["provenance"]="UNIT TEST ONLY: invented collector, not a real host run"

    def test_simulation_is_false_green_rejected(self):
        r=self.run_eval()
        self.assertTrue(r["blocks_merge"])
        self.assertTrue(all(x["server"]==x["answer"]=="pass" and x["channel"]=="simulated" and x["host_evidence"]!="evidenced_pass" for x in r["rows"]))

    def test_manual_cannot_pass_observed_policy(self):
        for r in self.rs:r["channel"]="manual"
        self.assertTrue(self.run_eval()["blocks_merge"])

    def test_observed_claim_requires_provenance(self):
        self.rs[0]["channel"]="observed"
        self.rs[0]["provenance"]="  "
        with self.assertRaises(ValueError):self.run_eval()

    def test_evidenced_pass_is_only_a_bound_claim(self):
        self.claimed_observed()
        result=self.run_eval()
        self.assertFalse(result["blocks_merge"])
        self.assertTrue(all(x["host_evidence"]=="evidenced_pass" for x in result["rows"]))
        self.assertIn("self-attested",result["limitations"])

    def test_every_binding_is_checked(self):
        for key,value in [("commit","b"*40),("fixture_hash","b"*64),("schema_hash","b"*64),("policy_hash","b"*64),("test_id","other_challenge_123"),("host","claude"),("tool","different")]:
            with self.subTest(key=key):
                bad=copy.deepcopy(self.rs);bad[0][key]=value
                row=self.run_eval(bad)["rows"][0]
                self.assertEqual(row["server"],"unverified")
                self.assertIn("binding mismatch: "+key,row["reasons"])

    def test_freshness_and_future(self):
        for seconds in (-3601,60):
            bad=copy.deepcopy(self.rs)
            bad[0]["issued_at"]=(datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat()
            row=self.run_eval(bad)["rows"][0]
            self.assertEqual(row["freshness"],"stale")
            self.assertEqual(row["answer"],"unverified")

    def test_duplicate_receipt_rejected(self):
        self.rs.append(copy.deepcopy(self.rs[0]))
        self.assertIn("duplicate/replayed receipt for fixture",self.run_eval()["rows"][0]["reasons"])

    def test_missing_evidence_visible(self):
        report=self.run_eval([])
        self.assertTrue(report["blocks_merge"])
        self.assertTrue(all(x["host_evidence"]==x["answer"]==x["server"]=="not_attempted" for x in report["rows"]))

    def test_states_distinct(self):
        for state in ("no_response","transport_error","tool_error","not_attempted"):
            with self.subTest(state=state):
                bad=copy.deepcopy(self.rs);bad[0]["state"]=state
                row=self.run_eval(bad)["rows"][0]
                self.assertEqual(row["host_evidence"],state)
                self.assertEqual(row["server"],"not_attempted")
                self.assertTrue(row["blocks_merge"])

    def test_wrong_answer_independent_of_tool(self):
        self.claimed_observed();self.rs[0]["answer"]={"clock_time":"09:00"}
        row=self.run_eval()["rows"][0]
        self.assertEqual((row["server"],row["host_evidence"],row["answer"]),("pass","answer_wrong","fail"))

    def test_wrong_tool_independent_of_correct_answer(self):
        self.claimed_observed();self.rs[0]["tool_output"]={}
        row=self.run_eval()["rows"][0]
        self.assertEqual((row["server"],row["answer"]),("fail","pass"))
        self.assertTrue(row["blocks_merge"])

    def test_schema_rejects_extra_and_wrong_types(self):
        for key,value in [("version",True),("commit",123),("channel","ci-green"),("state","pass"),("test_id","../oops")]:
            bad=copy.deepcopy(self.rs[0]);bad[key]=value
            with self.assertRaises(ValueError):validate_receipt(bad)
        bad=copy.deepcopy(self.rs[0]);bad["extra"]="private"
        with self.assertRaises(ValueError):validate_receipt(bad)

    def test_unknown_receipt_and_duplicate_fixture(self):
        self.rs[0]["fixture_id"]="unknown"
        with self.assertRaises(ValueError):self.run_eval()
        self.bundle["fixtures"].append(self.bundle["fixtures"][0])
        with self.assertRaises(ValueError):self.run_eval([])

    def test_policy_selection_and_fail_closed(self):
        p=copy.deepcopy(self.policy)
        p["rules"].append(dict(p["rules"][0],tool="exam",host="chatgpt",require_host=False,allowed_channels=["simulated"]))
        # Policy change invalidates old receipts; then explicitly bind new receipts.
        self.assertTrue(self.run_eval(policy=p)["rows"][0]["blocks_merge"])
        for r in self.rs:r["policy_hash"]=digest(p)
        result=self.run_eval(policy=p)
        self.assertFalse(result["rows"][0]["blocks_merge"])
        self.assertTrue(result["rows"][1]["blocks_merge"])
        self.assertEqual(result["rows"][0]["channel"],"simulated")
        p["rules"].append(copy.deepcopy(p["rules"][-1]))
        with self.assertRaises(ValueError):self.run_eval(policy=p)

    def test_invalid_policy_rejected(self):
        for value in (0,-1,999999,True,"3600"):
            p=copy.deepcopy(self.policy);p["max_age_seconds"]=value
            with self.assertRaises(ValueError):validate_policy(p)

    def test_base_head_regression_and_removed_fixture(self):
        self.claimed_observed();base=self.run_eval()
        self.rs[0]["answer"]={};head=self.run_eval();head["commit"]="b"*40
        diff=compare(base,head)
        self.assertTrue(diff["blocks_merge"])
        self.assertTrue(diff["comparable_contracts"])
        self.assertEqual(diff["changes"][0]["changes"]["answer"],{"base":"pass","head":"fail"})
        head=copy.deepcopy(base);head["rows"].pop()
        self.assertTrue(compare(base,head)["blocks_merge"])

    def test_contract_changes_not_silently_comparable(self):
        self.claimed_observed();base=self.run_eval();head=copy.deepcopy(base)
        head["policy_hash"]="b"*64
        self.assertTrue(compare(base,head)["contract_changed"])
        self.assertTrue(compare(base,head)["blocks_merge"])

    def test_redacted_summary_excludes_raw_payloads(self):
        self.rs[0]["provenance"]="SYNTHETIC_SECRET_SENTINEL"
        self.rs[0]["answer"]={"private":"SYNTHETIC_SECRET_SENTINEL"}
        text=json.dumps(self.run_eval())+cli.markdown(self.run_eval())
        self.assertNotIn("SYNTHETIC_SECRET_SENTINEL",text)
        self.assertNotIn("tool_output",text)

    def test_canonical_type_precision(self):
        self.assertNotEqual(digest(True),digest(1))
        self.assertNotEqual(digest("0.0060"),digest("0.006"))


class OracleTests(unittest.TestCase):
    def setUp(self):self.b=load(DATA/"fixtures.json")

    def test_paired_metamorphic_cases(self):
        checks=cli.behavioral(self.b)
        self.assertGreaterEqual(len(checks),7)
        self.assertTrue(all(x["pass"] for x in checks),checks)

    def test_exam_preserves_uncertainty_and_no_time(self):
        out=execute("exam",self.b["fixtures"][0]["input"])
        self.assertEqual(out["Chemistry Paper 2"],{"date":"17 May","period":"Periods 3–4","clock_time":None,"rooms":[],"status":"reported"})
        self.assertEqual(out["Physics"]["rooms"],["B07","C14"])
        self.assertEqual(out["Physics"]["status"],"ambiguous")
        self.assertEqual(out["History"],{"status":"unresolved"})

    def test_revision_budget_and_extra_hour(self):
        a=execute("revision",self.b["fixtures"][1]["input"])
        b=execute("revision",self.b["fixtures"][2]["input"])
        self.assertEqual((a["requested"],a["scheduled"],a["deferred"]),(360,240,120))
        self.assertEqual(b["plan"][-1],{"topic":"Circuits","minutes":60})
        self.assertEqual(b["remaining"],[{"topic":"Optics","minutes":60}])

    def test_lab_units_exclusion_and_slopes(self):
        out=execute("lab",self.b["fixtures"][-1]["input"])
        self.assertEqual(out["rows"][3]["extension_m"],"0.0060")
        self.assertIn("T04",out["warnings"][0])
        self.assertEqual(len(out["rows"]),5)
        self.assertEqual(out["excluded_from_retained_fit"],["T05"])
        self.assertEqual(out["all_slope_m_per_N"],"0.002382857")
        self.assertEqual(out["retained_slope_m_per_N"],"0.002002703")


class CliTests(unittest.TestCase):
    def test_entry_point_and_one_time_challenge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def run(*args):return subprocess.run([sys.executable,"-m","mergeproof",*args],capture_output=True,text=True)
            c=root/"challenge.json";rs=root/"receipts.json";out=root/"out";ledger=root/"ledger"
            self.assertEqual(run("challenge","--host","chatgpt","--out",str(c)).returncode,0)
            self.assertEqual(run("challenge","--host","chatgpt","--out",str(c)).returncode,2)
            self.assertEqual(run("template","--challenge",str(c),"--out",str(rs)).returncode,0)
            args=("check","--challenge",str(c),"--receipts",str(rs),"--out",str(out),"--ledger",str(ledger),"--annotations")
            first=run(*args)
            self.assertEqual(first.returncode,1,first.stderr)
            self.assertIn("::error title=MergeProof::",first.stdout)
            self.assertTrue(load(out/"report.json")["blocks_merge"])
            self.assertEqual(run(*args).returncode,2)
            self.assertEqual(run("review",str(out/"report.json")).returncode,0)
            diff=root/"diff.json"
            self.assertEqual(run("compare",str(out/"report.json"),str(out/"report.json"),"--out",str(diff)).returncode,1)

    def test_entry_point_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=subprocess.run([sys.executable,"-m","mergeproof","demo","--out",tmp],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr+p.stdout)
            self.assertTrue(load(Path(tmp)/"report.json")["blocks_merge"])
            self.assertTrue(all(x["pass"] for x in load(Path(tmp)/"behavioral.json")["checks"]))

    def test_schema_mirror(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(SCHEMA,load(root/"schemas/receipt.schema.json"))

    def test_action_user_entry_point_rejects_absent_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(__file__).resolve().parents[1]
            summary=Path(tmp)/"summary.md"
            env=dict(os.environ,MP_ACTION=str(root),MP_OUT=str(Path(tmp)/"out"),MP_HOST="claude",MP_CHALLENGE="",MP_RECEIPTS="",MP_FIXTURES="",MP_POLICY="",MP_BASE="",GITHUB_STEP_SUMMARY=str(summary))
            p=subprocess.run([sys.executable,"scripts/action_entry.py"],capture_output=True,text=True,env=env)
            self.assertEqual(p.returncode,1,p.stderr+p.stdout)
            report=load(Path(tmp)/"out/report.json")
            self.assertTrue(report["blocks_merge"])
            self.assertTrue(all(r["host_evidence"]=="not_attempted" for r in report["rows"]))
            self.assertIn("::error title=MergeProof::",p.stdout)
            self.assertIn("BLOCKED",summary.read_text())

    def test_expired_and_pre_challenge_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);cpath=root/"challenge.json";rpath=root/"receipts.json"
            b,p=load(DATA/"fixtures.json"),load(DATA/"policy.json")
            c=cli.challenge(b,p,cli.commit_sha(),"claude")
            rs=cli.receipts(b,p,c)
            rs[0]["issued_at"]=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
            cli.write(cpath,c);cli.write(rpath,rs)
            args=["check","--challenge",str(cpath),"--receipts",str(rpath),"--out",str(root/"out"),"--ledger",str(root/"ledger")]
            self.assertEqual(cli.main(args),2)
            c["created_at"]=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
            cli.write(cpath,c)
            self.assertEqual(cli.main(args),2)
            self.assertFalse((root/"out/report.json").exists())

    def test_malformed_input_no_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"bad";f.write_text("PRIVATE_SENTINEL")
            p=subprocess.run([sys.executable,"-m","mergeproof","--policy",str(f),"demo"],capture_output=True,text=True)
            self.assertEqual(p.returncode,2)
            self.assertNotIn("PRIVATE_SENTINEL",p.stderr+p.stdout)


if __name__=="__main__":unittest.main()
