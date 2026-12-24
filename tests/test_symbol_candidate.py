"""Tests for pinned symbol candidate fixture and explicit status semantics (CD-01)."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import code_dsl_candidate  # noqa: E402
import code_dsl_check  # noqa: E402


class SymbolCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_path = ROOT / "examples" / "valid" / "symbol-candidate-pinned.code-dsl.json"
        cls.fixture = json.loads(cls.fixture_path.read_text(encoding="utf-8"))

    def test_fixture_passes_conformance_and_stays_candidate_without_semantic_match(self) -> None:
        self.assertEqual([], code_dsl_check.load_and_validate(self.fixture_path))
        before = copy.deepcopy(self.fixture)
        result = code_dsl_candidate.assess_symbol_candidate(self.fixture)
        self.assertEqual(before, self.fixture)
        self.assertEqual("candidate", result["status"])
        self.assertEqual("billing::BillingActor", result["symbol"])
        self.assertEqual(["subactor://event/billing.v1.InvoiceCreated"], result["references"])
        self.assertEqual("fedcba9876543210fedcba9876543210fedcba98", result["workspace_revision"])
        self.assertEqual("NOT_DEPLOYED", result["deployment_status"])
        self.assertIs(result["pass_claimed"], False)
        self.assertIs(result["execution_authority"], False)

    def test_semantic_match_without_deployment_never_claims_pass(self) -> None:
        result = code_dsl_candidate.assess_symbol_candidate(
            self.fixture, semantic_match_verified=True, deployment_verified=False
        )
        self.assertEqual("verified_no_deployment", result["status"])
        self.assertEqual("NOT_DEPLOYED", result["deployment_status"])
        self.assertIs(result["pass_claimed"], False)
        self.assertIs(result["execution_authority"], False)

    def test_dirty_revision_and_invalid_document_never_pass(self) -> None:
        dirty = copy.deepcopy(self.fixture)
        dirty["documents"][0]["git"]["dirty"] = True
        for doc in dirty["documents"]:
            if doc.get("kind") == "snapshot":
                doc["subject"]["dirty"] = True
        self.assertEqual("unpinned", code_dsl_candidate.assess_symbol_candidate(dirty)["status"])

        invalid = copy.deepcopy(self.fixture)
        invalid["unexpected"] = True
        res = code_dsl_candidate.assess_symbol_candidate(
            invalid, semantic_match_verified=True, deployment_verified=True
        )
        self.assertEqual("invalid", res["status"])
        self.assertIs(res["pass_claimed"], False)


if __name__ == "__main__":
    unittest.main()
