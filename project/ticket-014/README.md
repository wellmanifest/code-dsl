# Ticket 014: Pin validation-layers.v1.json contract in dsl-manifest standardsLock

- **ID**: ticket-014
- **Owner**: tom
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION: User authorized continuing after `wellmanifest/dsl` PR #55 (`98e2be012194840a458ecaa46c2bd6e9b5f9e006`) fixed non-`DSL-` prefixes and `"critical"` severity in `validation-layers.v1.json`.

Pin the published `wellmanifest/dsl` contracts in `examples/dsl-manifest.json` `standardsLock`:
- `revision`: `98e2be012194840a458ecaa46c2bd6e9b5f9e006`
- `https://wellmanifest.com/schemas/dsl-manifest/v1`: `sha256:d128a2cab0459fab91788a062875242dc5cfd62fd9f37cab49c8adb42b28901d`
- `https://wellmanifest.dev/schemas/dsl/validation-layers.v1.json`: `sha256:30abae9e2a51e2a4380311eabc8e363762fde55900ce06c768c950e0858b4ff1`
- Add `test_dsl_manifest_pins_validation_layers_schema_and_validates` in `tests/test_code_dsl_layers.py`.

## Acceptance criteria

- [x] AC-01: `examples/dsl-manifest.json` pins `98e2be012194840a458ecaa46c2bd6e9b5f9e006` and exact SHA-256 digests for both schemas and passes `dsl_check.py validate`.
- [x] AC-02: `tests/test_code_dsl_layers.py` verifies the lock entry, schema digest parity, and 0-error `Draft202012Validator` conformance against `spec/validation-layers.json`.
- [x] AC-03: `ruff`, `code_dsl_check.py layers --audit`, `self-test`, `unittest`, `pytest`, and `./project/governance-check.sh --base origin/main` pass with 0 errors.

## Evidence

- `ruff check src tests` & `ruff format --check src tests` -> clean.
- `python3 src/code_dsl_check.py layers --audit` & `self-test` -> PASS.
- `python3 -m unittest discover -s tests -v` & `python3 -m pytest -q` -> 23 passed, `GOV-PASS`.
- `python3 ../dsl/src/dsl_check.py validate examples/dsl-manifest.json` -> `DSL-PASS: passed (0 errors)`.
- `./project/governance-check.sh --base origin/main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
