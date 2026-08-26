from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any, Iterable


SUPPORTED_FORMULA_ID = "synthetic-hazard-index-v1"


class CalculationError(ValueError):
    """Base class for explicit, reviewable calculation failures."""


class SpecificationError(CalculationError):
    """The versioned formula specification is absent or invalid."""


class InputValidationError(CalculationError):
    """An input is not covered by the frozen calculation contract."""


class UnknownCaseError(InputValidationError):
    """A unit, analyte, qualifier, or formula version is unsupported."""


@dataclass(frozen=True)
class AnalyteRule:
    threshold_mg_per_kg: Decimal
    weight: Decimal


@dataclass(frozen=True)
class FormulaSpec:
    formula_id: str
    version: str
    canonical_unit: str
    display_places: int
    target_hazard_index: Decimal
    non_detect_qualifier: str
    non_detect_fraction: Decimal
    non_detect_requires_review: bool
    unit_to_mg_per_kg: dict[str, Decimal]
    analytes: dict[str, AnalyteRule]
    canonical_json: str
    sha256: str


@dataclass(frozen=True)
class AnalyteInput:
    analyte: str
    value: Decimal
    unit: str
    qualifier: str = "="


@dataclass(frozen=True)
class AnalyteResult:
    analyte: str
    source_value: str
    source_unit: str
    qualifier: str
    normalized_mg_per_kg: str
    threshold_mg_per_kg: str
    weighted_ratio: str


@dataclass(frozen=True)
class CalculationResult:
    formula_id: str
    formula_version: str
    total_hazard_index: str
    classification: str
    analytes: tuple[AnalyteResult, ...]
    technician_review_flags: tuple[str, ...]


def _decimal(value: Any, label: str) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise SpecificationError(f"{label} must be a decimal-compatible value") from exc
    if not parsed.is_finite():
        raise SpecificationError(f"{label} must be finite")
    return parsed


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def load_spec(path: Path) -> FormulaSpec:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecificationError(f"Cannot load formula specification: {path}") from exc

    formula_id = raw.get("formula_id")
    if formula_id != SUPPORTED_FORMULA_ID:
        raise UnknownCaseError(f"Unsupported formula_id: {formula_id!r}")

    display_places = raw.get("display_places")
    if not isinstance(display_places, int) or not 0 <= display_places <= 12:
        raise SpecificationError("display_places must be an integer from 0 through 12")

    non_detect = raw.get("non_detect_policy") or {}
    unit_map_raw = raw.get("unit_to_mg_per_kg") or {}
    analytes_raw = raw.get("analytes") or {}
    if not unit_map_raw or not analytes_raw:
        raise SpecificationError("The unit map and analyte rules cannot be empty")

    unit_map = {name: _decimal(factor, f"unit {name}") for name, factor in unit_map_raw.items()}
    if any(factor <= 0 for factor in unit_map.values()):
        raise SpecificationError("Unit conversion factors must be positive")

    analytes: dict[str, AnalyteRule] = {}
    for name, rule in analytes_raw.items():
        threshold = _decimal(rule.get("threshold_mg_per_kg"), f"{name} threshold")
        weight = _decimal(rule.get("weight"), f"{name} weight")
        if threshold <= 0 or weight <= 0:
            raise SpecificationError(f"{name} threshold and weight must be positive")
        analytes[name] = AnalyteRule(threshold_mg_per_kg=threshold, weight=weight)

    canonical_json = _stable_json(raw)
    return FormulaSpec(
        formula_id=formula_id,
        version=str(raw.get("version") or ""),
        canonical_unit=str(raw.get("canonical_unit") or ""),
        display_places=display_places,
        target_hazard_index=_decimal(raw.get("target_hazard_index"), "target_hazard_index"),
        non_detect_qualifier=str(non_detect.get("qualifier") or ""),
        non_detect_fraction=_decimal(non_detect.get("substitution_fraction"), "substitution_fraction"),
        non_detect_requires_review=bool(non_detect.get("requires_technician_review")),
        unit_to_mg_per_kg=unit_map,
        analytes=analytes,
        canonical_json=canonical_json,
        sha256=hashlib.sha256(canonical_json.encode("ascii")).hexdigest(),
    )


def _quantizer(places: int) -> Decimal:
    return Decimal("1").scaleb(-places)


def _display(value: Decimal, places: int) -> str:
    return format(value.quantize(_quantizer(places), rounding=ROUND_HALF_UP), "f")


def _normalize(item: AnalyteInput, spec: FormulaSpec) -> tuple[Decimal, bool]:
    if item.analyte not in spec.analytes:
        raise UnknownCaseError(f"Unknown analyte: {item.analyte}")
    if item.unit not in spec.unit_to_mg_per_kg:
        raise UnknownCaseError(f"Unsupported unit: {item.unit}")
    if item.qualifier not in {"=", spec.non_detect_qualifier}:
        raise UnknownCaseError(f"Unsupported qualifier: {item.qualifier}")
    if not item.value.is_finite() or item.value < 0:
        raise InputValidationError(f"{item.analyte} value must be finite and non-negative")

    normalized = item.value * spec.unit_to_mg_per_kg[item.unit]
    was_censored = item.qualifier == spec.non_detect_qualifier
    if was_censored:
        normalized *= spec.non_detect_fraction
    return normalized, was_censored


def calculate(inputs: Iterable[AnalyteInput], spec: FormulaSpec) -> CalculationResult:
    items = tuple(inputs)
    if not items:
        raise InputValidationError("At least one analyte input is required")

    seen: set[str] = set()
    rows: list[AnalyteResult] = []
    flags: list[str] = []
    total = Decimal("0")

    with localcontext() as context:
        context.prec = 28
        for item in sorted(items, key=lambda value: value.analyte):
            if item.analyte in seen:
                raise InputValidationError(f"Duplicate analyte: {item.analyte}")
            seen.add(item.analyte)
            normalized, was_censored = _normalize(item, spec)
            rule = spec.analytes[item.analyte]
            ratio = (normalized / rule.threshold_mg_per_kg) * rule.weight
            total += ratio

            if normalized > rule.threshold_mg_per_kg:
                flags.append(f"THRESHOLD_EXCEEDED:{item.analyte}")
            if was_censored and spec.non_detect_requires_review:
                flags.append(f"NON_DETECT_POLICY_REVIEW:{item.analyte}")

            rows.append(
                AnalyteResult(
                    analyte=item.analyte,
                    source_value=format(item.value, "f"),
                    source_unit=item.unit,
                    qualifier=item.qualifier,
                    normalized_mg_per_kg=_display(normalized, spec.display_places),
                    threshold_mg_per_kg=_display(rule.threshold_mg_per_kg, spec.display_places),
                    weighted_ratio=_display(ratio, spec.display_places),
                )
            )

    classification = "WITHIN_SYNTHETIC_LIMIT" if total < spec.target_hazard_index else "TECHNICIAN_REVIEW_REQUIRED"
    if classification == "TECHNICIAN_REVIEW_REQUIRED":
        flags.append("COMBINED_INDEX_AT_OR_ABOVE_TARGET")

    return CalculationResult(
        formula_id=spec.formula_id,
        formula_version=spec.version,
        total_hazard_index=_display(total, spec.display_places),
        classification=classification,
        analytes=tuple(rows),
        technician_review_flags=tuple(sorted(set(flags))),
    )


def reverse_solve_limit(
    analyte: str,
    fixed_inputs: Iterable[AnalyteInput],
    spec: FormulaSpec,
    *,
    target_hazard_index: Decimal | None = None,
) -> Decimal:
    if analyte not in spec.analytes:
        raise UnknownCaseError(f"Unknown analyte: {analyte}")
    fixed = tuple(fixed_inputs)
    if any(item.analyte == analyte for item in fixed):
        raise InputValidationError("The reverse-solved analyte cannot also be a fixed input")

    target = target_hazard_index if target_hazard_index is not None else spec.target_hazard_index
    if not target.is_finite() or target <= 0:
        raise InputValidationError("target_hazard_index must be finite and positive")

    fixed_total = Decimal(calculate(fixed, spec).total_hazard_index) if fixed else Decimal("0")
    remaining = target - fixed_total
    if remaining <= 0:
        raise InputValidationError("Fixed inputs already meet or exceed the reverse-solve target")

    rule = spec.analytes[analyte]
    solved = (remaining * rule.threshold_mg_per_kg) / rule.weight
    return solved.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def build_audit(
    *,
    run_id: str,
    generated_at: str,
    inputs: Iterable[AnalyteInput],
    result: CalculationResult,
    spec: FormulaSpec,
) -> dict[str, Any]:
    input_rows = [
        {
            "analyte": item.analyte,
            "value": format(item.value, "f"),
            "unit": item.unit,
            "qualifier": item.qualifier,
        }
        for item in sorted(inputs, key=lambda value: value.analyte)
    ]
    input_json = _stable_json(input_rows)
    result_payload = asdict(result)
    return {
        "run_id": run_id,
        "generated_at": generated_at,
        "formula": {
            "id": spec.formula_id,
            "version": spec.version,
            "spec_sha256": spec.sha256,
        },
        "input_sha256": hashlib.sha256(input_json.encode("ascii")).hexdigest(),
        "inputs": input_rows,
        "result": result_payload,
        "provenance": {
            "numeric_path": "deterministic_decimal_only",
            "llm_used_for_numeric_values": False,
            "sample_data": "synthetic",
        },
    }


def write_audit(path: Path, audit: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
