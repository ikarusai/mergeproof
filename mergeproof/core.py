"""Fail-closed evaluator. Receipts are claims, never cryptographic attestations."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).parent / "data"
SCHEMA = json.loads((DATA / "receipt.schema.json").read_text())
CHANNELS = {"simulated", "manual", "observed"}
STATES = {"not_attempted", "no_response", "returned", "tool_error", "transport_error"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def utc(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("timezone required")
    return d.astimezone(timezone.utc)


def validate_receipt(r):
    if not isinstance(r, dict) or set(r) != set(SCHEMA["required"]):
        raise ValueError("receipt fields must match v1 schema")
    for key in ("version", "commit", "fixture_hash", "schema_hash", "policy_hash", "test_id", "fixture_id", "host", "tool", "channel", "issued_at", "state", "provenance"):
        if key == "version":
            if type(r[key]) is not int or r[key] != 1:
                raise ValueError("unsupported receipt version")
        elif not isinstance(r[key], str):
            raise ValueError("receipt field must be string: " + key)
    if not re.fullmatch(r"[0-9a-f]{40}", r["commit"]):
        raise ValueError("full commit SHA required")
    for key in ("fixture_hash", "schema_hash", "policy_hash"):
        if not re.fullmatch(r"[0-9a-f]{64}", r[key]):
            raise ValueError("invalid " + key)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", r["test_id"]):
        raise ValueError("invalid one-time test ID")
    if not r["fixture_id"] or not r["host"] or not r["tool"]:
        raise ValueError("empty binding")
    if r["channel"] not in CHANNELS or r["state"] not in STATES:
        raise ValueError("invalid channel or state")
    if r["channel"] == "observed" and not r["provenance"].strip():
        raise ValueError("observed claims require provenance")
    utc(r["issued_at"])


def validate_policy(p):
    if not isinstance(p,dict) or set(p) != {"version","max_age_seconds","rules"} or type(p.get("version")) is not int or p["version"] != 1 or type(p.get("max_age_seconds")) is not int or not 1 <= p["max_age_seconds"] <= 86400:
        raise ValueError("invalid policy version or freshness window")
    if not isinstance(p.get("rules"), list) or not p["rules"]:
        raise ValueError("policy rules required")
    for rule in p["rules"]:
        if set(rule) != {"tool", "host", "require_server", "require_host", "require_answer", "allowed_channels"}:
            raise ValueError("invalid policy rule fields")
        if any(type(rule[k]) is not bool for k in ("require_server", "require_host", "require_answer")):
            raise ValueError("policy flags must be booleans")
        if not all(isinstance(rule[k], str) and rule[k] for k in ("tool", "host")):
            raise ValueError("invalid policy selector")
        if not rule["allowed_channels"] or not set(rule["allowed_channels"]) <= CHANNELS:
            raise ValueError("invalid policy channels")


def rule_for(policy, tool, host):
    matches = [r for r in policy["rules"] if r["tool"] in ("*",tool) and r["host"] in ("*",host)]
    if not matches:
        raise ValueError("no policy for tool/host")
    scores = [(int(r["tool"] != "*") + int(r["host"] != "*"), i, r) for i,r in enumerate(matches)]
    top = max(x[0] for x in scores)
    winners = [x[2] for x in scores if x[0] == top]
    if len(winners) != 1:
        raise ValueError("ambiguous policy rules")
    return winners[0]


def evaluate(bundle, policy, receipts, commit, host, test_id, now=None):
    validate_policy(policy)
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("full commit SHA required")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", test_id):
        raise ValueError("invalid one-time test ID")
    if not isinstance(bundle,dict) or set(bundle) != {"version","fixtures"} or type(bundle["version"]) is not int or not isinstance(bundle["fixtures"],list):
        raise ValueError("invalid fixture bundle")
    fixtures = bundle["fixtures"]
    for f in fixtures:
        if not isinstance(f,dict) or set(f) != {"id","tool","input","expected"} or not all(isinstance(f[k],str) and f[k] for k in ("id","tool")):
            raise ValueError("invalid fixture")
    ids = [f["id"] for f in fixtures]
    if bundle.get("version") != 1 or not ids or len(set(ids)) != len(ids):
        raise ValueError("invalid or duplicate fixtures")
    for receipt in receipts:
        validate_receipt(receipt)
        if receipt["fixture_id"] not in ids:
            raise ValueError("unknown fixture receipt")
    now = now or datetime.now(timezone.utc)
    rows = []
    for f in fixtures:
        rule = rule_for(policy, f["tool"], host)
        rs = [r for r in receipts if r["fixture_id"] == f["id"]]
        issues = []
        server = "not_attempted"
        answer = "not_attempted"
        host_state = "not_attempted"
        channel = "none"
        freshness = "unverified"
        if len(rs) > 1:
            issues.append("duplicate/replayed receipt for fixture")
        elif rs:
            r = rs[0]
            channel = r["channel"]
            bindings = {"commit":commit,"fixture_hash":digest(f),"schema_hash":digest(SCHEMA),"policy_hash":digest(policy),"host":host,"tool":f["tool"],"test_id":test_id}
            issues.extend("binding mismatch: " + k for k,v in bindings.items() if r[k] != v)
            age = (now - utc(r["issued_at"])).total_seconds()
            freshness = "fresh" if 0 <= age <= policy["max_age_seconds"] else "stale"
            if freshness == "stale":
                issues.append("stale or future receipt")
            if issues:
                host_state = "unverified"
                server = answer = "unverified"
            else:
                host_state = r["state"]
                if r["state"] == "returned":
                    # JSON canonical comparison rejects bool/number and string/number coercion.
                    server = "pass" if digest(r["tool_output"]) == digest(f["expected"]) else "fail"
                    answer = "pass" if digest(r["answer"]) == digest(f["expected"]) else "fail"
                    host_state = "evidenced_pass" if server == answer == "pass" and channel == "observed" else ("answer_wrong" if answer == "fail" else "returned")
        if rule["require_server"] and server != "pass":
            issues.append("server assertion not passed")
        if rule["require_answer"] and answer != "pass":
            issues.append("final answer not passed")
        if rule["require_host"] and host_state != "evidenced_pass":
            issues.append("observed host pass required")
        if channel != "none" and channel not in rule["allowed_channels"]:
            issues.append("evidence channel rejected by policy")
        rows.append({"fixture":f["id"],"tool":f["tool"],"host":host,"server":server,"host_evidence":host_state,"answer":answer,"channel":channel,"freshness":freshness,"blocks_merge":bool(issues),"reasons":issues,"next_diagnostic":diagnostic(host_state,server,answer,issues)})
    return {"version":1,"commit":commit,"test_id":test_id,"fixture_bundle_hash":digest(bundle),"schema_hash":digest(SCHEMA),"policy_hash":digest(policy),"generated_at":now.isoformat(),"blocks_merge":any(r["blocks_merge"] for r in rows),"rows":rows,"limitations":"Receipt channel and provenance are self-attested; hashes bind claims but do not prove host origin or honest collection. CI success is not host proof."}


def diagnostic(host_state, server, answer, issues):
    if any("binding" in x or "stale" in x or "replayed" in x for x in issues):
        return "Collect a fresh receipt for this commit and a new challenge; do not relabel old evidence."
    if host_state == "transport_error":
        return "Check local transport configuration with synthetic input, then retry a fresh challenge."
    if host_state in ("not_attempted", "no_response", "unverified"):
        return "Capture an authorized host call and response for this fixture."
    if host_state == "tool_error" or server == "fail":
        return "Compare tool output with the deterministic oracle."
    if answer == "fail":
        return "Check final answer preservation of units, ambiguity and omissions."
    if host_state != "evidenced_pass":
        return "Run an authorized real host check; simulation/manual evidence remains visible."
    return "Review collection provenance and policy before merging."


def compare(base, head):
    if base.get("version") != 1 or head.get("version") != 1:
        raise ValueError("unsupported report version")
    before = { (r["fixture"],r["host"]):r for r in base["rows"] }
    after = { (r["fixture"],r["host"]):r for r in head["rows"] }
    changes = []
    keys = ("server","host_evidence","answer","channel","freshness","blocks_merge","reasons")
    for k in sorted(set(before)|set(after)):
        b,a=before.get(k),after.get(k)
        delta = {field:{"base":b.get(field) if b else None,"head":a.get(field) if a else None} for field in keys if not b or not a or b.get(field)!=a.get(field)}
        if delta:
            changes.append({"fixture":k[0],"host":k[1],"changes":delta,"blocks_merge":a["blocks_merge"] if a else True,"next_diagnostic":a["next_diagnostic"] if a else "Restore or explicitly review the removed fixture."})
    compatible = all(base.get(k)==head.get(k) for k in ("fixture_bundle_hash","schema_hash","policy_hash"))
    return {"version":1,"base_commit":base["commit"],"head_commit":head["commit"],"comparable_contracts":compatible,"contract_changed":not compatible,"blocks_merge":head["blocks_merge"] or not compatible or bool(set(before)-set(after)),"changes":changes}
