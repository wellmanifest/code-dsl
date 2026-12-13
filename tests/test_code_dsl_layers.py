from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import code_dsl_layers  # noqa: E402


class CodeDslValidationLayersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = code_dsl_layers.load_registry(ROOT)

    def clone(self) -> dict[str, Any]:
        return copy.deepcopy(self.registry)

    def test_committed_registry_passes_with_three_layers_and_four_reasons(self) -> None:
        report = code_dsl_layers.check_layers(ROOT)
        self.assertFalse(report.failed, [item.message for item in report.findings])
        self.assertEqual(["L2", "L3", "L4"], [layer["id"] for layer in self.registry["layers"]])
        missing = self.registry["audit"]["missingLayers"]
        self.assertEqual({"L0", "L1", "L5", "L6"}, set(missing))
        audit = code_dsl_layers.audit_codes(ROOT, self.registry)
        expected_codes = ["CODE-BOUNDARY-001", "CODE-SEMANTIC-001", "CODE-SYNTAX-001"]
        self.assertEqual(expected_codes, audit["emitted"])
        self.assertEqual(expected_codes, audit["registered"])
        self.assertEqual([], audit["declaredUnregistered"])
        self.assertEqual([], audit["unexpected"])
        self.assertEqual([], audit["unresolved"])
        self.assertEqual([], audit["unemittedRules"])

    def test_emptied_layer_and_ordering_mutations_fail(self) -> None:
        emptied = self.clone()
        emptied["layers"][0]["rules"] = []
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, emptied).has_code("DSL-COVERAGE-001")
        )

        reordered = self.clone()
        reordered["layers"] = list(reversed(reordered["layers"]))
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, reordered).has_code("DSL-COVERAGE-001")
        )

        unknown_layer = self.clone()
        unknown_layer["layers"][0]["id"] = "L9"
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, unknown_layer).has_code("DSL-COVERAGE-001")
        )

        duplicated_layer = self.clone()
        duplicated_layer["layers"][1]["id"] = "L2"
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, duplicated_layer).has_code("DSL-COVERAGE-001")
        )

    def test_missing_layer_reason_mutations(self) -> None:
        unexplained = self.clone()
        del unexplained["audit"]["missingLayers"]["L6"]
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, unexplained).has_code("DSL-COVERAGE-003")
        )

        short_reason = self.clone()
        short_reason["audit"]["missingLayers"]["L6"] = "none"
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, short_reason).has_code("DSL-COVERAGE-003")
        )

        partial = self.clone()
        partial["layers"] = [layer for layer in partial["layers"] if layer["id"] != "L4"]
        partial["audit"]["missingLayers"]["L4"] = (
            "L4 semantic rules are intentionally omitted in this partial test registry"
        )
        partial_report = code_dsl_layers.validate_registry(ROOT, partial)
        self.assertFalse(partial_report.failed, [item.message for item in partial_report.findings])

    def test_fixture_checker_field_and_code_mutations(self) -> None:
        reused = self.clone()
        reused["layers"][0]["rules"][0]["fixtures"]["reject"] = copy.deepcopy(
            reused["layers"][0]["rules"][0]["fixtures"]["accept"]
        )
        self.assertTrue(code_dsl_layers.validate_registry(ROOT, reused).has_code("DSL-REF-002"))

        missing_fixture = self.clone()
        del missing_fixture["layers"][0]["rules"][0]["fixtures"]["reject"]
        self.assertTrue(
            code_dsl_layers.run_rule_fixtures(ROOT, missing_fixture).has_code("DSL-REF-001")
        )

        silent = self.clone()
        silent["layers"][0]["rules"][0]["fixtures"]["reject"] = copy.deepcopy(
            silent["layers"][0]["rules"][0]["fixtures"]["accept"]
        )
        self.assertTrue(code_dsl_layers.run_rule_fixtures(ROOT, silent).has_code("DSL-FIXTURE-001"))

        noisy = self.clone()
        noisy["layers"][0]["rules"][0]["fixtures"]["accept"] = copy.deepcopy(
            noisy["layers"][0]["rules"][0]["fixtures"]["reject"]
        )
        self.assertTrue(code_dsl_layers.run_rule_fixtures(ROOT, noisy).has_code("DSL-FIXTURE-001"))

        unknown_checker = self.clone()
        unknown_checker["layers"][0]["rules"][0]["checker"] = "no_such_checker"
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, unknown_checker).has_code("DSL-SCHEMA-001")
        )

        for target in ("rule", "layer", "root", "audit"):
            extended = self.clone()
            if target == "rule":
                extended["layers"][0]["rules"][0]["extra"] = True
            elif target == "layer":
                extended["layers"][0]["extra"] = True
            elif target == "root":
                extended["extra"] = True
            else:
                extended["audit"]["extra"] = True
            self.assertTrue(
                code_dsl_layers.validate_registry(ROOT, extended).has_code("DSL-FIELDS-001"),
                target,
            )

        duplicated_code = self.clone()
        duplicated_code["layers"][1]["rules"][0]["id"] = "CODE-SYNTAX-001"
        self.assertTrue(
            code_dsl_layers.validate_registry(ROOT, duplicated_code).has_code("DSL-TOKEN-002")
        )

        for bad_code in ("DSL-TEXT-001", "code-syntax-001"):
            invalid_code = self.clone()
            invalid_code["layers"][0]["rules"][0]["id"] = bad_code
            self.assertTrue(
                code_dsl_layers.validate_registry(ROOT, invalid_code).has_code("DSL-TOKEN-001"),
                bad_code,
            )

    def test_code_audit_and_module_line_budgets(self) -> None:
        unregistered = self.clone()
        unregistered["layers"] = unregistered["layers"][:-1]
        self.assertTrue(
            code_dsl_layers.run_code_audit(ROOT, unregistered).has_code("DSL-COVERAGE-002")
        )

        stale_debt = self.clone()
        stale_debt["audit"]["declaredUnregistered"] = ["CODE-SYNTAX-001"]
        self.assertTrue(
            code_dsl_layers.run_code_audit(ROOT, stale_debt).has_code("DSL-COVERAGE-002")
        )

        ghost_rule = self.clone()
        ghost_rule["layers"][0]["rules"].append(
            {
                "id": "CODE-GHOST-001",
                "severity": "error",
                "proves": "an unemitted rule must be rejected by the bidirectional audit",
                "remediation": "Emit the code from src or remove the unused rule from the registry",
                "checker": "validate_document",
                "fixtures": copy.deepcopy(ghost_rule["layers"][0]["rules"][0]["fixtures"]),
            }
        )
        self.assertTrue(
            code_dsl_layers.run_code_audit(ROOT, ghost_rule).has_code("DSL-COVERAGE-002")
        )

        for mod_name in ("code_dsl_layers.py", "code_dsl_check.py"):
            lines = len((ROOT / "src" / mod_name).read_text(encoding="utf-8").splitlines())
            self.assertLess(lines, 500, f"{mod_name} has {lines} lines")

    def test_cli_layers_and_self_test_paths(self) -> None:
        json_run = subprocess.run(
            [
                sys.executable,
                str(ROOT / "src" / "code_dsl_check.py"),
                "layers",
                "--root",
                str(ROOT),
                "--format",
                "json",
                "--audit",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, json_run.returncode, json_run.stderr or json_run.stdout)
        payload = json.loads(json_run.stdout)
        self.assertEqual("passed", payload["status"])
        self.assertEqual([], payload["audit"]["unexpected"])
        self.assertEqual([], payload["audit"]["unresolved"])
        self.assertEqual([], payload["audit"]["unemittedRules"])

        text_run = subprocess.run(
            [
                sys.executable,
                str(ROOT / "src" / "code_dsl_check.py"),
                "layers",
                "--root",
                str(ROOT),
                "--audit",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, text_run.returncode, text_run.stderr or text_run.stdout)
        expected_audit = (
            "audit: emitted=3 registered=3 declaredDebt=0 "
            "unexpected=0 unresolved=0 unemittedRules=0"
        )
        self.assertIn(expected_audit, text_run.stdout)

        self_test_run = subprocess.run(
            [sys.executable, str(ROOT / "src" / "code_dsl_check.py"), "self-test"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, self_test_run.returncode, self_test_run.stderr or self_test_run.stdout)
        self.assertIn("CODE-DSL SELF-TEST PASS", self_test_run.stdout)

    def test_dsl_manifest_pins_validation_layers_schema_and_validates(self) -> None:
        manifest = json.loads((ROOT / "examples" / "dsl-manifest.json").read_text(encoding="utf-8"))
        entries = manifest["standardsLock"]["entries"]
        dsl_entry = next(entry for entry in entries if entry["standard"] == "wellmanifest.dsl")
        self.assertEqual("98e2be012194840a458ecaa46c2bd6e9b5f9e006", dsl_entry["revision"])
        expected_ref = "https://wellmanifest.dev/schemas/dsl/validation-layers.v1.json"
        expected_digest = "sha256:30abae9e2a51e2a4380311eabc8e363762fde55900ce06c768c950e0858b4ff1"
        contracts = {item["ref"]: item["digest"] for item in dsl_entry["contracts"]}
        self.assertEqual(expected_digest, contracts.get(expected_ref))

        candidates = [
            ROOT.parent / "dsl" / "schemas" / "validation-layers.v1.json",
            ROOT.parents[2] / "dsl" / "schemas" / "validation-layers.v1.json",
        ]
        schema_path = next((path for path in candidates if path.is_file()), None)
        if schema_path is not None:
            observed = "sha256:" + hashlib.sha256(schema_path.read_bytes()).hexdigest()
            self.assertEqual(expected_digest, observed)
            try:
                from jsonschema import Draft202012Validator
            except ImportError:
                return
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            errors = list(Draft202012Validator(schema).iter_errors(self.registry))
            self.assertEqual([], [err.message for err in errors])


if __name__ == "__main__":
    unittest.main()
