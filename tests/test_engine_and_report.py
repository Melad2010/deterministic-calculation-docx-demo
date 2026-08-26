from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path
import sys

from docx import Document

SAMPLE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SAMPLE_ROOT))

from engine import (  # noqa: E402
    AnalyteInput,
    InputValidationError,
    UnknownCaseError,
    build_audit,
    calculate,
    load_spec,
    reverse_solve_limit,
)
from report import build_report  # noqa: E402


SPEC_PATH = SAMPLE_ROOT / "specs" / "formula_spec_v1.json"
RUN_ID = "SYNTHETIC-TEST-001"
GENERATED_AT = "2026-08-26T18:00:00+02:00"


def worked_inputs() -> tuple[AnalyteInput, ...]:
    return (
        AnalyteInput("arsenic", Decimal("10"), "mg/kg"),
        AnalyteInput("lead", Decimal("25000"), "ug/kg"),
    )


class EngineAndReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = load_spec(SPEC_PATH)

    def test_worked_example_matches_exact_expected_output(self) -> None:
        result = calculate(worked_inputs(), self.spec)

        self.assertEqual(result.total_hazard_index, "0.7500")
        self.assertEqual(result.classification, "WITHIN_SYNTHETIC_LIMIT")
        self.assertEqual(
            [(row.analyte, row.normalized_mg_per_kg, row.weighted_ratio) for row in result.analytes],
            [
                ("arsenic", "10.0000", "0.5000"),
                ("lead", "25.0000", "0.2500"),
            ],
        )
        self.assertEqual(result.technician_review_flags, ())

    def test_non_detect_policy_is_explicit_and_flagged(self) -> None:
        result = calculate((AnalyteInput("arsenic", Decimal("4"), "mg/kg", "<"),), self.spec)

        self.assertEqual(result.analytes[0].normalized_mg_per_kg, "2.0000")
        self.assertEqual(result.total_hazard_index, "0.1000")
        self.assertEqual(result.technician_review_flags, ("NON_DETECT_POLICY_REVIEW:arsenic",))

    def test_unknown_or_invalid_inputs_fail_loudly(self) -> None:
        cases = (
            (AnalyteInput("mercury", Decimal("1"), "mg/kg"), "Unknown analyte"),
            (AnalyteInput("lead", Decimal("1"), "ppm"), "Unsupported unit"),
            (AnalyteInput("lead", Decimal("1"), "mg/kg", "~"), "Unsupported qualifier"),
            (AnalyteInput("lead", Decimal("-1"), "mg/kg"), "finite and non-negative"),
        )
        for item, message in cases:
            with self.subTest(item=item):
                with self.assertRaisesRegex((UnknownCaseError, InputValidationError), message):
                    calculate((item,), self.spec)

    def test_duplicate_analyte_is_rejected(self) -> None:
        with self.assertRaisesRegex(InputValidationError, "Duplicate analyte"):
            calculate(
                (
                    AnalyteInput("arsenic", Decimal("1"), "mg/kg"),
                    AnalyteInput("arsenic", Decimal("2"), "mg/kg"),
                ),
                self.spec,
            )

    def test_unknown_formula_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            raw = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
            raw["formula_id"] = "unknown-formula-v2"
            path = Path(directory) / "unknown.json"
            path.write_text(json.dumps(raw), encoding="utf-8")

            with self.assertRaisesRegex(UnknownCaseError, "Unsupported formula_id"):
                load_spec(path)

    def test_reverse_solver_matches_direct_forward_calculation(self) -> None:
        fixed = (AnalyteInput("lead", Decimal("25"), "mg/kg"),)
        solved_arsenic = reverse_solve_limit("arsenic", fixed, self.spec)

        self.assertEqual(solved_arsenic, Decimal("15.000000"))
        result = calculate(fixed + (AnalyteInput("arsenic", solved_arsenic, "mg/kg"),), self.spec)
        self.assertEqual(result.total_hazard_index, "1.0000")
        self.assertEqual(result.classification, "TECHNICIAN_REVIEW_REQUIRED")

    def test_reverse_solver_rejects_exhausted_target(self) -> None:
        with self.assertRaisesRegex(InputValidationError, "already meet or exceed"):
            reverse_solve_limit(
                "arsenic",
                (AnalyteInput("lead", Decimal("100"), "mg/kg"),),
                self.spec,
            )

    def test_audit_payload_is_stable_and_proves_numeric_boundary(self) -> None:
        inputs = worked_inputs()
        result = calculate(inputs, self.spec)
        first = build_audit(run_id=RUN_ID, generated_at=GENERATED_AT, inputs=inputs, result=result, spec=self.spec)
        second = build_audit(
            run_id=RUN_ID,
            generated_at=GENERATED_AT,
            inputs=reversed(inputs),
            result=result,
            spec=self.spec,
        )

        self.assertEqual(first, second)
        self.assertEqual(
            first["provenance"],
            {
                "numeric_path": "deterministic_decimal_only",
                "llm_used_for_numeric_values": False,
                "sample_data": "synthetic",
            },
        )
        self.assertEqual(len(first["formula"]["spec_sha256"]), 64)
        self.assertEqual(len(first["input_sha256"]), 64)

    def test_report_contains_traceability_and_is_document_xml_reproducible(self) -> None:
        inputs = (
            AnalyteInput("arsenic", Decimal("4"), "mg/kg", "<"),
            AnalyteInput("lead", Decimal("120"), "mg/kg"),
        )
        result = calculate(inputs, self.spec)
        audit = build_audit(run_id=RUN_ID, generated_at=GENERATED_AT, inputs=inputs, result=result, spec=self.spec)
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.docx"
            second = Path(directory) / "second.docx"
            build_report(first, audit)
            build_report(second, audit)

            document = Document(first)
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            table_text = "\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)
            combined = text + "\n" + table_text
            self.assertIn("Owner-created tested capability sample", combined)
            self.assertIn("Pure Python Decimal operations", combined)
            self.assertIn("Annex A - Technician review flags", text)
            self.assertIn(audit["formula"]["spec_sha256"], combined)
            self.assertIn("NON_DETECT_POLICY_REVIEW:arsenic", combined)
            self.assertIn("THRESHOLD_EXCEEDED:lead", combined)

            with zipfile.ZipFile(first) as first_zip, zipfile.ZipFile(second) as second_zip:
                self.assertEqual(first_zip.read("word/document.xml"), second_zip.read("word/document.xml"))


if __name__ == "__main__":
    unittest.main()
