# Ticket 020: close-dockuri-output-schemas

- **ID**: ticket-020
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Close the 4 non-closed `outputSchema` entries in `spec/dockuri.json` (`validate_code_dsl_document`, `load_and_validate_code_dsl_file`, `validate_code_dsl_target`, `check_code_dsl_layers`) while preserving the 3 already-closed entries, and add recursive closed-`outputSchema` verification in `tests/test_dockuri_manifest.py`.

Zero edits to runtime `.py` files. Preserves `authority: "catalog_only_no_execution_grant"`, `grants_execution_authority: false`, and `production_gate: HOLD`.

## Acceptance criteria

- [x] AC-01: All 7 operations in `spec/dockuri.json` classify as `closed` under CoTutorial `_classify_output_schema`; unit tests, `ruff`, `governance-check.sh`, and `wellman check` pass with 0 errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
