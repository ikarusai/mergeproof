# Releasing v1

1. Review the full diff and tracked-file list for personal data, credentials and copied source/license obligations. All shipped examples must remain original synthetic data. Inspect workflow permissions and pinned dependencies; do not weaken org/sandbox settings.
2. Run unit/CLI tests, offline demo and clean-clone smoke against the exact clean candidate commit. Test the installed console entry point in a disposable venv when packaging changes. CI validates the offline Action failure path and all software checks.
3. Review `report.json`, `summary.md`, `behavioral.json`, and base-vs-head changes. The demo release policy must remain blocked because evidence is simulated. Do not publish an observed-host claim without a real authorized collector run bound to the candidate commit.
4. Confirm repository visibility and exact pushed SHA. Verify the GitHub CI run head SHA and job conclusions, including the intentional missing-host gate failure accepted by its discrimination test.
5. Tag a reviewed v1.0.0 and v1 only after these checks, using the same SHA. Consumers should pin the full reviewed commit. Create GitHub release notes with validation evidence and explicit unverified host status; no package-registry upload is required for v1.

A green software-test workflow means evaluator tests passed. It is not the release-evidence gate for a downstream tool. Maintainers must configure their own required `MergeProof release check` job using trusted fresh host receipts if they want host proof to block merging. This repository changes no branch protection, org settings or host endpoints.
