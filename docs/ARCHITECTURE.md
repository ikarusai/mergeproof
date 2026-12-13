# Architecture

`python -m mergeproof` and the installed `mergeproof` script share `cli.main`. A composite Action invokes the same function using environment-supplied paths. Python standard library only; no network calls or plugin discovery.

Data flow: challenge → synthetic or authorized external collection → strict receipt shape/binding validation → per-fixture oracle evaluation → policy → allowlisted JSON/Markdown → PR annotations. A receipt compares the **entire structured output** and final answer with the fixture's exact JSON oracle; strings preserve significant units and decimal formatting. It does not use an LLM judge, fuzzy substring checks or a paid dependency.

`synthetic.py` is the original deterministic offline service: document comparison, minute budgeting, Decimal least-squares fits. `core.py` evaluates evidence and policy without executing tools. `cli.py` handles challenge creation, local replay ledger and review. `scripts/action_entry.py` is the reusable Action shim. Built-in fixture and receipt schema data ship inside the package.

Each report includes full candidate SHA, bundle/schema/policy hashes, test ID and generation timestamp. Each receipt binds its own fixture hash. JSON report fields are stable under version 1; incompatible formats require a major version. Schema files live in `schemas/`; receipt schema is also packaged as data and tested for parity. Unknown receipt fields and unsupported versions fail. Report rendering never includes raw tool output, answer or provenance. Fixture/tool/host identifiers are contract-controlled metadata, not a redaction guarantee for arbitrary sensitive names.

Behavioral checks: reverse exam and lab source order while preserving semantic output; introduce a second legitimate Chemistry room; inject transport/tool errors, no response and a wrong final answer. These are benign synthetic failures. The demo self-test checks that the release gate rejects them and rejects simulated proof. No offensive functions exist.

Base/head comparison does not hide removals or quietly compare different contracts. Contract changes are explicitly incompatible until reviewed. CI exercises offline software checks and asserts that the reusable Action fails when host receipts are absent. A successful CI run therefore contains an intentionally rejected release gate; its green result cannot be used as host evidence.
