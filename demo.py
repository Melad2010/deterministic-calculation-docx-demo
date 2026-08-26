from __future__ import annotations

from decimal import Decimal
from pathlib import Path

try:
    from .engine import AnalyteInput, build_audit, calculate, load_spec, write_audit
    from .report import build_report
except ImportError:  # Supports running the clean share-ready repository directly.
    from engine import AnalyteInput, build_audit, calculate, load_spec, write_audit
    from report import build_report


SAMPLE_ROOT = Path(__file__).resolve().parent
SPEC_PATH = SAMPLE_ROOT / "specs" / "formula_spec_v1.json"
OUTPUT_DIR = SAMPLE_ROOT / "output"
RUN_ID = "SYNTHETIC-2026-08-26-001"
GENERATED_AT = "2026-08-26T18:00:00+02:00"


def build_sample(output_dir: Path = OUTPUT_DIR) -> tuple[Path, Path]:
    spec = load_spec(SPEC_PATH)
    inputs = (
        AnalyteInput("arsenic", Decimal("4"), "mg/kg", "<"),
        AnalyteInput("lead", Decimal("120"), "mg/kg"),
    )
    result = calculate(inputs, spec)
    audit = build_audit(
        run_id=RUN_ID,
        generated_at=GENERATED_AT,
        inputs=inputs,
        result=result,
        spec=spec,
    )

    audit_path = output_dir / "calculation_audit.json"
    report_path = output_dir / "synthetic_calculation_report.docx"
    write_audit(audit_path, audit)
    build_report(report_path, audit)
    return audit_path, report_path


if __name__ == "__main__":
    audit_file, report_file = build_sample()
    print(f"AUDIT={audit_file}")
    print(f"REPORT={report_file}")
