# Ticket 013: Adopt validation-layer contract with 3 provable layers and 4 stated omissions

- **ID**: ticket-013
- **Owner**: tom
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION: User authorized finishing, testing, and publishing the validation-layer contract adoption in `wellmanifest/code-dsl` following the merge of `wellmanifest/dsl` PR #54 (`ticket-034`, `b7578f1`).

Adopt `wellmanifest.dsl/validation-layers/v1` in `wellmanifest/code-dsl` without inventing empty layers:
- `spec/validation-layers.json`: declare the 3 provable layers (`L2` `CODE-SYNTAX-001`, `L3` `CODE-BOUNDARY-001`, `L4` `CODE-SEMANTIC-001`) with inline `accept`/`reject` fixtures and state explicit reasons in `audit.missingLayers` for the 4 omitted layers (`L0`, `L1`, `L5`, `L6`).
- `src/code_dsl_layers.py`: implement dependency-free (`< 500` lines) registry validation, fixture execution, and bidirectional emitted-code audit (`CODE-*` literals in `src/*.py` vs registered rules).
- `src/code_dsl_check.py`: expose `layers [--root] [--format text|json] [--audit]` and include `check_layers(root)` inside `self-test`.
- `spec/CODE_DSL_STANDARD.md` and `examples/dsl-manifest.json`: document `python3 src/code_dsl_check.py layers --audit`, register the new artifacts, and refresh SHA-256 digests.
- `tests/test_code_dsl_layers.py`: verify registry acceptance, all mutation rejections (`DSL-COVERAGE-001/002/003`, `DSL-FIELDS-001`, `DSL-SCHEMA-001`, `DSL-TOKEN-001/002`, `DSL-REF-001/002`, `DSL-FIXTURE-001`), module line budgets, and real CLI subprocess paths.

## Acceptance criteria

- [x] AC-01: `spec/validation-layers.json` declares `L2`, `L3`, and `L4` with executable inline fixtures and explicit reasons for `L0`, `L1`, `L5`, and `L6`.
- [x] AC-02: `python3 src/code_dsl_check.py layers --audit` passes with `emitted=3 registered=3 declaredDebt=0 unexpected=0 unresolved=0 unemittedRules=0`.
- [x] AC-03: Mutation and CLI tests in `tests/test_code_dsl_layers.py` reject every corrupted registry variant and verify `src/code_dsl_layers.py` and `src/code_dsl_check.py` remain `< 500` lines.
- [x] AC-04: `ruff check`, `ruff format --check`, `code_dsl_check.py validate`, `code_dsl_check.py self-test`, `unittest`, `pytest`, `dsl_check.py validate examples/dsl-manifest.json`, and `./project/governance-check.sh --base origin/main` pass with 0 errors.

## Evidence

- `ruff check src tests` -> `All checks passed!`
- `ruff format --check src tests` -> 6 files already formatted.
- `python3 src/code_dsl_check.py layers --audit` -> `CODE-DSL LAYERS PASS: passed (0 errors)` (`emitted=3 registered=3 declaredDebt=0 unexpected=0 unresolved=0 unemittedRules=0`).
- `python3 src/code_dsl_check.py self-test` -> `CODE-DSL SELF-TEST PASS`.
- `python3 -m unittest discover -s tests -v` & `python3 -m pytest -q` -> 22 passed.
- `python3 ../dsl/src/dsl_check.py validate examples/dsl-manifest.json` -> `DSL-PASS: passed (0 errors)`.
- `./project/governance-check.sh --base origin/main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.

## Upstream schema note (`wellmanifest/dsl`)

Validating `spec/validation-layers.json` against `../dsl/schemas/validation-layers.v1.json` with `Draft202012Validator` fails on two upstream schema assumptions that reject real adopters:
1. `id` and `audit.declaredUnregistered` hardcode `^DSL-[A-Z]+(-[A-Z]+)?-[0-9]{3}$`, rejecting `CODE-*` (and any non-`DSL-` finding code prefix).
2. `rule.severity` allows only `["error", "warning"]`, rejecting `"critical"` (`CODE-BOUNDARY-001` is security-critical).

For this reason, `examples/dsl-manifest.json` does not pin `validation-layers.v1.json` in `standardsLock`, and `src/code_dsl_layers.py` accepts `CODE-*` and `{"critical", "error", "warning"}`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
