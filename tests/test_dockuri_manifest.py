"""Zero-skip conformance and live-invocation tests for spec/dockuri.json."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

MANIFEST_PATH = ROOT / "spec" / "dockuri.json"
VALID_DIR = ROOT / "examples" / "valid"
INVALID_DIR = ROOT / "examples" / "invalid"
VALID_WORKSPACE_PATH = VALID_DIR / "subactor-workspace.code-dsl.json"
VALID_CANDIDATE_PATH = VALID_DIR / "symbol-candidate-pinned.code-dsl.json"
INVALID_BOUNDARY_PATH = INVALID_DIR / "boundary-and-limit.code-dsl.json"


def _load_strict(path: Path) -> dict[str, Any]:
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _load_module_from_path(rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(f"code_dsl_manifest_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class CodeDslDockuriManifestTests(unittest.TestCase):
    def _assert_closed_output_schema(self, schema: Any, label: str) -> None:
        self.assertIsInstance(schema, dict, label)
        self.assertTrue(schema, label)
        for kw in ("anyOf", "oneOf"):
            branches = schema.get(kw)
            if isinstance(branches, list) and branches:
                for idx, branch in enumerate(branches):
                    self._assert_closed_output_schema(branch, f"{label}.{kw}[{idx}]")
                return
        schema_type = schema.get("type")
        type_list = (
            schema_type
            if isinstance(schema_type, list)
            else ([schema_type] if schema_type is not None else [])
        )
        if "object" in type_list:
            self.assertTrue("properties" in schema or "required" in schema, f"{label} bare object")
            additional = schema.get("additionalProperties")
            self.assertTrue(
                additional is False or (isinstance(additional, dict) and bool(additional)),
                f"{label} open object",
            )
            for prop_name, prop_schema in schema.get("properties", {}).items():
                self._assert_closed_output_schema(prop_schema, f"{label}.{prop_name}")
        if "array" in type_list:
            self.assertIsInstance(schema.get("items"), dict, f"{label} open array")
            self._assert_closed_output_schema(schema["items"], f"{label}.items")
        self.assertTrue(
            type_list or "const" in schema or "enum" in schema,
            f"{label} unconstrained",
        )

    def test_manifest_is_closed_pure_and_non_authoritative(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "wellmanifest-code-dsl")
        self.assertEqual(manifest["repository"], "https://github.com/wellmanifest/code-dsl")
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertEqual(len(ops), 7)
        ids = [op["id"] for op in ops]
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(uris), len(set(uris)))

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://wellmanifest-code-dsl/"), op["uri"])
            self.assertTrue(op["uri"].endswith("/v1"), op["uri"])
            self.assertTrue(op["effects"], op["id"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}), op["effects"])
            self.assertEqual(op["inputSchema"]["type"], "object")
            self.assertIs(op["inputSchema"]["additionalProperties"], False)
            self._assert_closed_output_schema(op.get("outputSchema"), f"{op['id']}.outputSchema")

        by_id = {op["id"]: op for op in ops}

        audit_out = by_id["audit_code_dsl_codes"]["outputSchema"]
        self.assertEqual(audit_out["type"], "object")
        self.assertIs(audit_out["additionalProperties"], False)
        self.assertEqual(
            set(audit_out["required"]),
            {
                "emitted",
                "registered",
                "unregistered",
                "declaredUnregistered",
                "unexpected",
                "unresolved",
                "unemittedRules",
            },
        )

        cand_out = by_id["assess_code_dsl_symbol_candidate"]["outputSchema"]
        self.assertEqual(cand_out["type"], "object")
        self.assertIs(cand_out["additionalProperties"], False)
        self.assertEqual(
            set(cand_out["required"]),
            {
                "status",
                "symbol",
                "references",
                "workspace_revision",
                "semantic_match_verified",
                "deployment_status",
                "pass_claimed",
                "execution_authority",
                "finding_count",
            },
        )
        self.assertIs(cand_out["properties"]["execution_authority"]["const"], False)

    def test_runtime_refs_resolve_and_invoke_all_seven_operations(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        resolved: dict[str, Any] = {}
        loaded_modules: dict[str, Any] = {}
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("src/"), rel_path)
            self.assertTrue((ROOT / rel_path).is_file(), rel_path)
            if rel_path not in loaded_modules:
                loaded_modules[rel_path] = _load_module_from_path(rel_path)
            fn = getattr(loaded_modules[rel_path], symbol)
            self.assertTrue(callable(fn), op["runtimeRef"])
            resolved[op["id"]] = fn

        valid_doc = _load_strict(VALID_WORKSPACE_PATH)
        invalid_doc = _load_strict(INVALID_BOUNDARY_PATH)
        candidate_doc = _load_strict(VALID_CANDIDATE_PATH)

        # 1. validate_code_dsl_document
        self.assertEqual(resolved["validate_code_dsl_document"](valid_doc), [])
        invalid_findings = resolved["validate_code_dsl_document"](invalid_doc)
        self.assertTrue(invalid_findings)
        invalid_codes = {f.code for f in invalid_findings}
        self.assertTrue({"CODE-SEMANTIC-001", "CODE-BOUNDARY-001"} <= invalid_codes)

        # 2. load_and_validate_code_dsl_file
        self.assertEqual(resolved["load_and_validate_code_dsl_file"](VALID_WORKSPACE_PATH), [])
        file_findings = resolved["load_and_validate_code_dsl_file"](INVALID_BOUNDARY_PATH)
        self.assertTrue(file_findings)
        self.assertTrue(
            {"CODE-SEMANTIC-001", "CODE-BOUNDARY-001"} <= {f.code for f in file_findings}
        )

        # 3. discover_code_dsl_documents
        discovered = resolved["discover_code_dsl_documents"](VALID_DIR)
        discovered_names = {Path(p).name for p in discovered}
        self.assertTrue(
            {VALID_WORKSPACE_PATH.name, VALID_CANDIDATE_PATH.name} <= discovered_names
        )

        # 4. validate_code_dsl_target
        valid_paths, valid_target_findings = resolved["validate_code_dsl_target"](VALID_DIR)
        self.assertGreaterEqual(len(valid_paths), 2)
        self.assertEqual(valid_target_findings, [])
        invalid_paths, invalid_target_findings = resolved["validate_code_dsl_target"](INVALID_DIR)
        self.assertTrue(invalid_paths)
        self.assertTrue(invalid_target_findings)

        # 5. check_code_dsl_layers
        layer_report = resolved["check_code_dsl_layers"](ROOT)
        self.assertIs(layer_report.failed, False)
        self.assertEqual(layer_report.findings, [])

        # 6. audit_code_dsl_codes
        registry = loaded_modules["src/code_dsl_layers.py"].load_registry(ROOT)
        audit = resolved["audit_code_dsl_codes"](ROOT, registry)
        by_id = {op["id"]: op for op in manifest["operations"]}
        audit_keys = set(by_id["audit_code_dsl_codes"]["outputSchema"]["required"])
        self.assertEqual(set(audit.keys()), audit_keys)
        self.assertEqual(audit["unexpected"], [])
        self.assertEqual(audit["unresolved"], [])
        self.assertEqual(audit["unemittedRules"], [])

        # 7. assess_code_dsl_symbol_candidate
        cand = resolved["assess_code_dsl_symbol_candidate"](candidate_doc)
        cand_keys = set(by_id["assess_code_dsl_symbol_candidate"]["outputSchema"]["required"])
        self.assertEqual(set(cand.keys()), cand_keys)
        self.assertEqual(cand["status"], "candidate")
        self.assertEqual(cand["deployment_status"], "NOT_DEPLOYED")
        self.assertIs(cand["pass_claimed"], False)
        self.assertIs(cand["execution_authority"], False)


if __name__ == "__main__":
    unittest.main()
