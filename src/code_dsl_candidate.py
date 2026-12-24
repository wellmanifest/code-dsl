"""Read-only candidate status evaluation for pinned Code DSL symbols (CD-01)."""

from __future__ import annotations

import copy
from typing import Any

from code_dsl_semantics import Validator
from code_dsl_shapes import SHA_RE


def assess_symbol_candidate(
    document_set: dict[str, Any],
    *,
    semantic_match_verified: bool = False,
    deployment_verified: bool = False,
) -> dict[str, Any]:
    """Classify a single pinned symbol with references without claiming absent deployment as PASS."""
    snapshot_input = copy.deepcopy(document_set)
    findings = Validator().validate(snapshot_input)
    if findings:
        return {
            "status": "invalid",
            "symbol": None,
            "references": [],
            "workspace_revision": None,
            "semantic_match_verified": False,
            "deployment_status": "NOT_DEPLOYED",
            "pass_claimed": False,
            "execution_authority": False,
            "finding_count": len(findings),
        }

    docs = snapshot_input["documents"]
    symbol_snaps = [
        doc
        for doc in docs
        if doc.get("kind") == "snapshot"
        and doc.get("operation") in ("document_symbols", "workspace_symbols")
        and doc.get("results", {}).get("symbols")
    ]
    symbols = [
        (snap, sym)
        for snap in symbol_snaps
        for sym in snap["results"]["symbols"]
    ]
    if len(symbols) != 1:
        return {
            "status": "ambiguous" if len(symbols) > 1 else "missing_symbol",
            "symbol": None,
            "references": [],
            "workspace_revision": None,
            "semantic_match_verified": False,
            "deployment_status": "NOT_DEPLOYED",
            "pass_claimed": False,
            "execution_authority": False,
            "finding_count": 0,
        }

    snap, sym = symbols[0]
    subject = snap.get("subject", {})
    revision = subject.get("workspaceRevision")
    references = list(sym.get("references", []))
    pinned = isinstance(revision, str) and SHA_RE.fullmatch(revision) is not None and not subject.get("dirty")
    if not pinned or not references:
        return {
            "status": "unpinned" if not pinned else "missing_references",
            "symbol": sym.get("qualifiedName"),
            "references": references,
            "workspace_revision": revision,
            "semantic_match_verified": False,
            "deployment_status": "NOT_DEPLOYED",
            "pass_claimed": False,
            "execution_authority": False,
            "finding_count": 0,
        }

    if not semantic_match_verified:
        status = "candidate"
        deployment_status = "NOT_DEPLOYED" if not deployment_verified else "DEPLOYED_UNVERIFIED_MATCH"
        pass_claimed = False
    elif not deployment_verified:
        status = "verified_no_deployment"
        deployment_status = "NOT_DEPLOYED"
        pass_claimed = False
    else:
        status = "verified_deployed"
        deployment_status = "DEPLOYED"
        pass_claimed = True

    return {
        "status": status,
        "symbol": sym.get("qualifiedName"),
        "references": references,
        "workspace_revision": revision,
        "semantic_match_verified": bool(semantic_match_verified),
        "deployment_status": deployment_status,
        "pass_claimed": pass_claimed,
        "execution_authority": False,
        "finding_count": 0,
    }
