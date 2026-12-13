# Stable v1 JSON interfaces

Receipt, challenge, fixture bundle, policy and report schemas use JSON Schema 2020-12. The runtime has no dependency on a schema library; its receipt/policy validators enforce operational shape and semantics, with additional commit/freshness/replay/selection checks beyond JSON Schema. Fixture inputs/expected values are intentionally tool-defined JSON. Consumers must enforce the explicit `version: 1` and treat new major versions as incompatible. Receipt hash is over the packaged receipt schema (mirrored here and tested for parity), not over a filesystem path.

Comparison output v1: `base_commit`, `head_commit`, `comparable_contracts`, `contract_changed`, `blocks_merge`, `changes[]`. Each change carries `fixture`, `host`, field-name-to-`{base,head}` mappings in `changes`, `blocks_merge`, `next_diagnostic`. Behavioral output v1: `checks[]` with `case` and boolean `pass`. Neither is an authenticated receipt.
