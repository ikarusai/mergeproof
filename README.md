# MergeProof

A standalone, offline-first release check for MCP tools used in ChatGPT and Claude.
MergeProof turns a collection of receipts into a commit-specific Markdown review and JSON report. It keeps three questions separate for every fixture: did the tool output meet its assertions, is there host tool-call evidence, and did the final answer preserve the result?

**v1 is an evidence evaluator, not a live host connector.** The 60-second demo uses original synthetic data. A green demo self-test never means ChatGPT or Claude passed. Receipt origin remains self-attested even when its channel says `observed`.

## Try it in 60 seconds

Python 3.9+ and Git; no runtime dependencies, account, paid service, MCP endpoint, or credentials needed.

```sh
git clone https://github.com/ikarusai/mergeproof.git
cd mergeproof
python3 -m mergeproof demo
python3 -m mergeproof review .mergeproof/demo/report.json
```

The demo exits 0 when its **discrimination self-tests** pass. Its release report is **BLOCKED**: server and answer oracles pass, but every host channel is `simulated`. It also writes separate reports for no response, tool errors, transport errors, not attempted, and a deliberately wrong answer, plus `behavioral.json` and `comparison.json`.

Optional installation: `python3 -m pip install .`, then use `mergeproof` in place of `python3 -m mergeproof`. Run the source quickstart from a checkout with a commit. The installed CLI evaluates the current Git checkout.

## A release check

Start from the exact clean candidate commit. Store collection files outside Git or under ignored `.mergeproof/`; never commit user transcripts or credentials.

```sh
mkdir -p .mergeproof
python3 -m mergeproof challenge --host claude --out .mergeproof/challenge.json
python3 -m mergeproof template --challenge .mergeproof/challenge.json --out .mergeproof/receipts.json
# Template receipts are SIMULATED. Collect authorized evidence using docs/EVIDENCE.md.
python3 -m mergeproof check --challenge .mergeproof/challenge.json --receipts .mergeproof/receipts.json --annotations
```

The template deliberately fails the default release policy. Every fixture needs fresh, correctly bound, observed-channel tool output AND a correct structured final answer to satisfy it. `check` exits **0** for policy passed, **1** for blocked, **2** for invalid input/replay/collection error. A challenge is consumed once even when the gate blocks. Generate a new challenge for a retry; preserve the one-time ledger. [Evidence collection and trust](docs/EVIDENCE.md) explains why simply changing the template label is not an observation.

## PR annotation / reusable Action

```yaml
permissions:
  contents: read
jobs:
  release-evidence:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - uses: ikarusai/mergeproof@v1 # Pin a reviewed full commit SHA in production.
        with:
          host: claude
          challenge: .mergeproof/challenge.json
          receipts: .mergeproof/receipts.json
```

Supply these files through your authorized collection/artifact process **for the exact checked-out commit**. Python 3.9+ must be available as `python3` on the runner. Without collection paths the Action creates a challenge, evaluates no receipts, emits `::error` annotations, and fails with every fixture visibly `not_attempted`. The Action appends its redacted table to the GitHub job summary; it does not post comments or require PR write permission. An annotation belongs to the workflow's commit and appears in the PR checks UI. It never starts a host or uploads payloads.

`fixtures`, `policy`, `base-report`, and `output` are optional inputs. By default outputs go into a unique runner temporary directory; an explicit output directory must be fresh and ignored by the target checkout. Paths are passed as environment data, never shell interpolation. Custom contracts use the JSON formats in [schemas](schemas/) and may define their own exact structured oracle. Most-specific tool/host rule wins; ties and uncovered selectors fail closed. Default policy requires observed host evidence for every tool/host; weakening it must receive normal code review. Simulated/manual rows keep their labels even if an explicitly permissive policy accepts them.

## Review a regression

```sh
python3 -m mergeproof compare base/report.json head/report.json --out .mergeproof/diff.json
```

Comparisons show server, host, answer, channel, freshness, blocking reason changes, and the smallest next diagnostic. A removed fixture or changed fixture/schema/policy hash blocks comparison until reviewed; skipped and unverified rows stay visible. Compare reports freshly produced by a trusted evaluator for their respective commits. Comparisons summarize evidence; they do not authenticate a report or renew its freshness.

## Included contract

Original synthetic fixtures reproduce the public [Study Tools](https://github.com/ikarusai/study-tools) example semantics. No source files, personal documents or original chat transcripts were copied.

- Chemistry Paper 2: **17 May, Periods 3–4**, `clock_time: null`. Physics rooms **B07/C14** remain ambiguous; omitted History is unresolved.
- Revision: **360 requested, 240 scheduled, 120 deferred**. An optional hour adds **60 Circuits**; **60 Optics** remains deferred.
- Lab: **T04 remains 0.0060 m**, with a unit warning. T05 is excluded only from the retained fit, remains in the displayed rows and all-row fit. Slopes: **0.002382857** all, **0.002002703 m/N** retained. These are original constructed measurements, not reconstructed original records.

## Why another check?

Use MCP Inspector for interactive protocol debugging, and broader evaluation tools such as Promptfoo or MCPJam for their respective workflows. MergeProof focuses on the small release-review gap: commit-bound receipts, independent evidence layers, false-green rejection, and an offline PR annotation demo. It does not discover tools or scrape hosts.

Four v1 upgrades go beyond a simple assertion script:

1. Commit, fixture, schema, policy, host, tool, freshness and one-time challenge binding; stale/replayed evidence fails closed.
2. Paired source-order and legitimate-ambiguity cases, plus no-response and wrong-answer injection to prove checks discriminate.
3. Base-vs-head explanations and per-tool/per-host policy that names whether a change blocks and what to check next.
4. Local redacted CLI review with a transport → tool output → answer diagnostic tree. No AI advice participates in gating.

See [architecture](docs/ARCHITECTURE.md), [limitations and threat model](docs/THREAT_MODEL.md), [contributing](CONTRIBUTING.md), [release procedure](docs/RELEASING.md), and [MIT license](LICENSE).
