# Contributing

Use Python 3.9+, Git and synthetic data only. Fork/clone, create a branch, then run:

```sh
python3 -m unittest discover -s tests -v
python3 -m mergeproof demo
python3 scripts/clean_clone_smoke.py
```

Clean-clone smoke checks the current committed source, so commit intended changes first. Add tests for meaningful behavior and false-green failure paths. Keep host evidence labels, missing checks, clock-time omissions, units and ambiguity visible. Never add personal files, chat transcripts, real credentials, live-host scraping, exploit development or paid runtime dependencies.

Changes to schema/policy/oracles must explain reviewer impact and migrations; incompatible versioned fields need a major version. PRs should state which user entry point was exercised, whether a result is simulated/manual/observed, the exact tested commit and what remains unverified. Do not claim a real host pass from unit tests. Run a staged diff/privacy review before publication. Report security issues through the repository owner's published GitHub contact; do not include real secrets in public issues.
