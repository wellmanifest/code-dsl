"""Validation-layer contract and emitted-code audit for Wellmanifest Code DSL."""

from __future__ import annotations

import errno
import json
import os
import re
import stat
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

LAYERS: tuple[str, ...] = ("L0", "L1", "L2", "L3", "L4", "L5", "L6")
REGISTRY_SCHEMA = "wellmanifest.dsl/validation-layers/v1"
REGISTRY_RELATIVE = "spec/validation-layers.json"

CODE_PATTERN = re.compile(r"^CODE-[A-Z]+(?:-[A-Z]+)?-[0-9]{3}$")
EMITTED_PATTERN = re.compile(r'"(CODE-[A-Z]+(?:-[A-Z]+)?-[0-9]{3})"')
SEVERITIES = frozenset({"critical", "error", "warning"})
MAX_REGISTRY_BYTES = 262_144
MIN_SENTENCE = 12


class LayerContractError(Exception):
    """Raised when the validation-layer registry cannot be safely loaded."""


@dataclass(frozen=True)
class LayerFinding:
    code: str
    message: str
    path: str = REGISTRY_RELATIVE


class LayerReport:
    """Deterministic report for validation-layer checks and emitted-code audits."""

    def __init__(self) -> None:
        self.findings: list[LayerFinding] = []

    def error(self, code: str, message: str, path: str = REGISTRY_RELATIVE) -> None:
        self.findings.append(LayerFinding(code=code, message=message, path=path))

    def extend(self, other: LayerReport) -> None:
        self.findings.extend(other.findings)

    @property
    def failed(self) -> bool:
        return bool(self.findings)

    def has_code(self, code: str) -> bool:
        return any(item.code == code for item in self.findings)

    def render(self, fmt: str = "text", audit: dict[str, Any] | None = None) -> str:
        if fmt == "json":
            payload: dict[str, Any] = {
                "schema": "wellmanifest.code/validation-layers-report/v1",
                "status": "failed" if self.failed else "passed",
                "errorCount": len(self.findings),
                "findings": [asdict(item) for item in self.findings],
            }
            if audit is not None:
                payload["audit"] = audit
            return json.dumps(payload, indent=2, sort_keys=True, allow_nan=False)

        lines = (
            [f"CODE-DSL LAYERS FAIL: {len(self.findings)} error(s)"]
            + [f"{item.code} {item.path}: {item.message}" for item in self.findings]
            if self.failed
            else ["CODE-DSL LAYERS PASS: passed (0 errors)"]
        )
        if audit is not None:
            lines.append(
                "audit: emitted={} registered={} declaredDebt={} unexpected={} "
                "unresolved={} unemittedRules={}".format(
                    len(audit["emitted"]),
                    len(audit["registered"]),
                    len(audit["declaredUnregistered"]),
                    len(audit["unexpected"]),
                    len(audit["unresolved"]),
                    len(audit["unemittedRules"]),
                )
            )
        return "\n".join(lines)


def _registry_path(root: Path) -> Path:
    from code_dsl_check import _check_no_symlink_ancestors

    rel = Path(REGISTRY_RELATIVE)
    if rel.is_absolute() or ".." in rel.parts:
        raise LayerContractError(f"unsafe registry path: {REGISTRY_RELATIVE}")
    target = root / rel
    try:
        _check_no_symlink_ancestors(target, include_self=True)
    except ValueError as exc:
        raise LayerContractError(f"unsafe registry path: {exc}") from exc
    if target.is_symlink() or not target.is_file():
        raise LayerContractError(f"registry is missing: {REGISTRY_RELATIVE}")
    if target.stat().st_size > MAX_REGISTRY_BYTES:
        raise LayerContractError(f"registry exceeds {MAX_REGISTRY_BYTES} bytes")
    return target


def load_registry(root: Path) -> dict[str, Any]:
    """Read spec/validation-layers.json through strict, symlink-safe I/O."""
    from code_dsl_check import _strict_loads

    target = _registry_path(root)
    raw_path = os.fspath(target)
    lst = os.lstat(raw_path)
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        raise LayerContractError("registry must be a regular non-symlink file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(raw_path, flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise LayerContractError("symlink registry is forbidden") from exc
        raise LayerContractError(f"cannot open registry: {exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != (lst.st_dev, lst.st_ino):
            raise LayerContractError("registry file changed or is not a regular file")
        if st.st_size > MAX_REGISTRY_BYTES:
            raise LayerContractError(f"registry exceeds {MAX_REGISTRY_BYTES} bytes")
        chunks = bytearray()
        while True:
            chunk = os.read(fd, min(65536, MAX_REGISTRY_BYTES + 1 - len(chunks)))
            if not chunk:
                break
            chunks.extend(chunk)
            if len(chunks) > MAX_REGISTRY_BYTES:
                raise LayerContractError(f"registry exceeds {MAX_REGISTRY_BYTES} bytes")
    finally:
        os.close(fd)
    try:
        registry = _strict_loads(bytes(chunks).decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise LayerContractError(f"registry is not valid JSON: {exc}") from exc
    if not isinstance(registry, dict):
        raise LayerContractError("registry must be a JSON object")
    return registry


def check_document(root: Path, fixture: Any) -> list[str]:
    """Execute the deterministic Code DSL validator and return sorted unique codes."""
    del root
    from code_dsl_check import validate_document

    return sorted({finding.code for finding in validate_document(fixture)})


CHECKS: dict[str, Callable[[Path, Any], list[str]]] = {
    "validate_document": check_document,
}


def _validate_rule(rule: Any, seen_codes: set[str]) -> LayerReport:
    report = LayerReport()
    if not isinstance(rule, dict):
        report.error("DSL-SCHEMA-001", "each rule must be an object")
        return report
    expected = {"id", "severity", "proves", "remediation", "checker", "fixtures"}
    if set(rule) != expected:
        report.error("DSL-FIELDS-001", f"rule declares only {sorted(expected)}")
        return report

    code = rule.get("id")
    if not isinstance(code, str) or not CODE_PATTERN.match(code):
        report.error("DSL-TOKEN-001", f"rule id {code!r} must match {CODE_PATTERN.pattern}")
    elif code in seen_codes:
        report.error("DSL-TOKEN-002", f"rule id {code} is declared twice")
    else:
        seen_codes.add(code)

    if rule.get("severity") not in SEVERITIES:
        report.error("DSL-SCHEMA-001", f"rule {code} severity must be one of {sorted(SEVERITIES)}")
    for field in ("proves", "remediation"):
        value = rule.get(field)
        if not isinstance(value, str) or len(value) < MIN_SENTENCE:
            report.error("DSL-SCHEMA-001", f"rule {code} {field} must be one actionable sentence")
    if rule.get("checker") not in CHECKS:
        report.error("DSL-SCHEMA-001", f"rule {code} has unknown checker {rule.get('checker')!r}")

    fixtures = rule.get("fixtures")
    if not isinstance(fixtures, dict) or set(fixtures) != {"accept", "reject"}:
        report.error("DSL-SCHEMA-001", f"rule {code} needs accept and reject fixtures")
        return report
    if not all(isinstance(value, dict) and value for value in fixtures.values()):
        report.error("DSL-SCHEMA-001", f"rule {code} fixtures must be non-empty inline objects")
    if fixtures.get("accept") == fixtures.get("reject"):
        report.error("DSL-REF-002", f"rule {code} accept and reject must differ")
    return report


def _validate_audit(audit: Any, declared_set: set[str], report: LayerReport) -> None:
    if not isinstance(audit, dict) or set(audit) - {"declaredUnregistered", "missingLayers"}:
        report.error(
            "DSL-FIELDS-001", "audit declares only 'declaredUnregistered' and 'missingLayers'"
        )
        return
    if "declaredUnregistered" in audit:
        debt = audit["declaredUnregistered"]
        if not isinstance(debt, list) or not all(
            isinstance(code, str) and CODE_PATTERN.match(code) for code in debt
        ):
            report.error(
                "DSL-SCHEMA-001",
                "audit.declaredUnregistered must list codes that match the pattern",
            )
        elif len(set(debt)) != len(debt):
            report.error("DSL-TOKEN-002", "audit.declaredUnregistered repeats a code")
    if "missingLayers" in audit:
        missing_layers = audit["missingLayers"]
        if (
            not isinstance(missing_layers, dict)
            or not set(missing_layers) <= set(LAYERS)
            or not all(
                isinstance(value, str) and len(value) >= MIN_SENTENCE
                for value in missing_layers.values()
            )
        ):
            report.error(
                "DSL-SCHEMA-001",
                "audit.missingLayers must map undeclared layers to a stated reason",
            )
        elif set(missing_layers) & declared_set:
            report.error(
                "DSL-SCHEMA-001",
                "audit.missingLayers must not list a declared layer",
            )


def validate_registry(root: Path, registry: dict[str, Any]) -> LayerReport:
    """Validate the layer registry as a closed governed document before executing rules."""
    del root
    report = LayerReport()
    if set(registry) - {"schema", "layers", "audit"}:
        report.error(
            "DSL-FIELDS-001",
            "registry declares only 'schema', 'layers' and optional 'audit'",
        )
        return report
    if "schema" not in registry or "layers" not in registry:
        report.error("DSL-SCHEMA-001", "registry requires 'schema' and 'layers'")
        return report
    if registry.get("schema") != REGISTRY_SCHEMA:
        report.error("DSL-SCHEMA-001", f"registry schema must be {REGISTRY_SCHEMA}")
        return report
    layers = registry.get("layers")
    if not isinstance(layers, list):
        report.error("DSL-SCHEMA-001", "registry.layers must be an array")
        return report
    if not layers:
        report.error("DSL-COVERAGE-001", "registry.layers must declare at least one layer")
        return report

    declared = [layer.get("id") for layer in layers if isinstance(layer, dict)]
    unknown_ids = [layer_id for layer_id in declared if layer_id not in LAYERS]
    if unknown_ids:
        report.error("DSL-COVERAGE-001", f"every declared layer must be one of {LAYERS}")
    if len(set(declared)) != len(declared):
        report.error("DSL-COVERAGE-001", "a layer is declared twice")
    if not unknown_ids and declared != sorted(declared, key=LAYERS.index):
        report.error("DSL-COVERAGE-001", "declared layers must follow the canonical order")

    raw_audit = registry.get("audit")
    missing_map = raw_audit.get("missingLayers") if isinstance(raw_audit, dict) else None
    missing_map = missing_map if isinstance(missing_map, dict) else {}
    valid_declared = {layer_id for layer_id in declared if layer_id in LAYERS}
    for missing in sorted(set(LAYERS) - valid_declared, key=LAYERS.index):
        reason = missing_map.get(missing)
        if not isinstance(reason, str) or len(reason) < MIN_SENTENCE:
            report.error(
                "DSL-COVERAGE-003",
                f"layer {missing} is not declared and has no stated reason",
            )

    seen_codes: set[str] = set()
    for layer in layers:
        if not isinstance(layer, dict):
            report.error("DSL-SCHEMA-001", "each layer must be an object")
            continue
        if set(layer) != {"id", "order", "proves", "rules"}:
            report.error("DSL-FIELDS-001", "layer declares only id/order/proves/rules")
        layer_id = layer.get("id")
        order = layer.get("order")
        if layer_id in LAYERS and (
            isinstance(order, bool) or not isinstance(order, int) or order != LAYERS.index(layer_id)
        ):
            report.error("DSL-SCHEMA-001", f"layer {layer_id} order must match canonical index")
        proves = layer.get("proves")
        if not isinstance(proves, str) or len(proves) < MIN_SENTENCE:
            report.error("DSL-SCHEMA-001", "layer.proves must state the proven property")
        rules = layer.get("rules")
        if not isinstance(rules, list) or not rules:
            report.error("DSL-COVERAGE-001", f"layer {layer_id} has no rule")
            continue
        for rule in rules:
            report.extend(_validate_rule(rule, seen_codes))

    if "audit" in registry:
        _validate_audit(raw_audit, valid_declared, report)
    return report


def run_rule_fixtures(root: Path, registry: dict[str, Any]) -> LayerReport:
    """Execute every rule: accept must stay silent, reject must fire its own code."""
    report = LayerReport()
    for layer in registry.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        for rule in layer.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            code = rule.get("id")
            checker = CHECKS.get(rule.get("checker") or "")
            fixtures = rule.get("fixtures")
            if checker is None or not isinstance(fixtures, dict):
                continue
            for kind, expected in (("accept", []), ("reject", [code])):
                try:
                    fired = checker(root, fixtures[kind])
                except (KeyError, TypeError):
                    report.error("DSL-REF-001", f"rule {code} has no {kind} fixture")
                    continue
                if fired != expected:
                    report.error(
                        "DSL-FIXTURE-001",
                        f"rule {code} {kind} produced {fired}, expected {expected}",
                    )
    return report


def emitted_codes(root: Path, relative: str = "src") -> dict[str, list[str]]:
    """Map every emitted CODE-* literal to the Python source modules containing it."""
    found: dict[str, list[str]] = {}
    for path in sorted((root / relative).glob("*.py")):
        for code in EMITTED_PATTERN.findall(path.read_text(encoding="utf-8")):
            found.setdefault(code, []).append(path.name)
    return found


def registered_codes(registry: dict[str, Any]) -> list[str]:
    """Return every rule id declared in the validation-layer registry."""
    codes: list[str] = []
    for layer in registry.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        for rule in layer.get("rules") or []:
            if isinstance(rule, dict) and isinstance(rule.get("id"), str):
                codes.append(rule["id"])
    return codes


def audit_codes(root: Path, registry: dict[str, Any]) -> dict[str, Any]:
    """Compare emitted CODE-* literals against registered rules in both directions."""
    emitted = emitted_codes(root)
    registered = registered_codes(registry)
    audit_section = registry.get("audit")
    declared = sorted(
        (audit_section.get("declaredUnregistered") if isinstance(audit_section, dict) else None)
        or []
    )
    unregistered = sorted(set(emitted) - set(registered))
    return {
        "emitted": sorted(emitted),
        "registered": sorted(registered),
        "unregistered": unregistered,
        "declaredUnregistered": declared,
        "unexpected": sorted(set(unregistered) - set(declared)),
        "unresolved": sorted(set(declared) - set(unregistered)),
        "unemittedRules": sorted(set(registered) - set(emitted)),
    }


def run_code_audit(root: Path, registry: dict[str, Any]) -> LayerReport:
    """Fail if any emitted code lacks a rule, debt is stale, or a rule is unemitted."""
    report = LayerReport()
    try:
        audit = audit_codes(root, registry)
    except OSError as exc:
        report.error("DSL-COVERAGE-002", f"code audit could not read the sources: {exc}")
        return report
    if audit["unexpected"]:
        report.error(
            "DSL-COVERAGE-002",
            f"codes emitted without a registered rule: {audit['unexpected']}",
        )
    if audit["unresolved"]:
        report.error(
            "DSL-COVERAGE-002",
            f"declared debt no longer matches emitted codes: {audit['unresolved']}",
        )
    if audit["unemittedRules"]:
        report.error(
            "DSL-COVERAGE-002",
            f"registered rules never emitted by src/*.py: {audit['unemittedRules']}",
        )
    return report


def check_layers(root: Path) -> LayerReport:
    """Full validation-layer contract: shape, coverage, reasons, fixtures, and code audit."""
    report = LayerReport()
    try:
        registry = load_registry(root)
    except LayerContractError as exc:
        report.error("DSL-SCHEMA-001", str(exc))
        return report
    report.extend(validate_registry(root, registry))
    if report.failed:
        return report
    report.extend(run_rule_fixtures(root, registry))
    report.extend(run_code_audit(root, registry))
    return report
